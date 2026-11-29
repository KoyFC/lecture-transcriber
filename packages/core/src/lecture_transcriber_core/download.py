"""Verified, resumable file downloads."""

import os
import sys
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from http import HTTPStatus
from pathlib import Path
from typing import BinaryIO

import httpx

from lecture_transcriber_core.remote_file import RemoteFile, VerificationError

ProgressCallback = Callable[[int, int], None]
"""Called with (bytes_done, bytes_total)."""

_CHUNK_SIZE = 1024 * 1024
_LOCK_TIMEOUT_S = 600.0


class DownloadError(Exception):
    """A download failed."""


def _try_lock(handle: BinaryIO) -> bool:
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


@contextmanager
def _exclusive(lock_path: Path) -> Generator[None]:
    """Hold a cross-process lock so two downloads of one file never interleave."""
    with lock_path.open("a+b") as handle:
        deadline = time.monotonic() + _LOCK_TIMEOUT_S
        while not _try_lock(handle):
            if time.monotonic() > deadline:
                raise DownloadError(f"timed out waiting for {lock_path}")
            time.sleep(0.1)
        yield  # closing the handle releases the lock


class Downloader:
    """Downloads ``RemoteFile`` objects, resuming interrupted transfers."""

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(follow_redirects=True, timeout=30.0)

    def download(
        self, remote: RemoteFile, destination: Path, progress: ProgressCallback | None = None
    ) -> Path:
        """Return ``destination``, downloading it first unless it is already valid."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        with _exclusive(destination.with_name(destination.name + ".lock")):
            if remote.is_satisfied_by(destination):
                return destination
            part = destination.with_name(destination.name + ".part")
            self._transfer(remote, part, progress)
            try:
                remote.verify(part)
            except VerificationError:
                part.unlink()
                raise
            os.replace(part, destination)
            return destination

    def _transfer(self, remote: RemoteFile, part: Path, progress: ProgressCallback | None) -> None:
        offset = part.stat().st_size if part.exists() else 0
        if offset > remote.size:
            part.unlink()
            offset = 0
        if offset == remote.size:
            return
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        try:
            with self._client.stream("GET", remote.url, headers=headers) as response:
                if response.status_code == HTTPStatus.PARTIAL_CONTENT and offset:
                    mode = "ab"
                elif response.status_code == HTTPStatus.OK:
                    mode, offset = "wb", 0  # the server ignored Range and sends everything
                else:
                    raise DownloadError(f"HTTP {response.status_code} for {remote.url}")
                with part.open(mode) as out:
                    for chunk in response.iter_bytes(_CHUNK_SIZE):
                        out.write(chunk)
                        offset += len(chunk)
                        if progress:
                            progress(offset, remote.size)
        except httpx.HTTPError as exc:
            raise DownloadError(f"download failed for {remote.url}: {exc}") from exc
