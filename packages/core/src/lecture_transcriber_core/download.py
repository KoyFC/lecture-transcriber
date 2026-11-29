"""Verified, resumable file downloads."""

import contextlib
import hashlib
import os
import sys
import time
from collections.abc import Callable, Generator
from pathlib import Path

import httpx

Progress = Callable[[int, int], None]
"""Called with (bytes_done, bytes_total)."""

_CHUNK = 1024 * 1024
_LOCK_TIMEOUT_S = 600.0


class DownloadError(Exception):
    """A download failed."""


class VerificationError(DownloadError):
    """The downloaded file did not match the expected size or SHA-256."""


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


@contextlib.contextmanager
def _file_lock(path: Path) -> Generator[None]:
    """Hold an exclusive cross-process lock on ``path`` (blocks until free)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+b")
    deadline = time.monotonic() + _LOCK_TIMEOUT_S
    try:
        while True:
            try:
                if sys.platform == "win32":
                    import msvcrt

                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise DownloadError(f"timed out waiting for lock {path}") from None
                time.sleep(0.1)
        yield
    finally:
        handle.close()


def download_verified(
    url: str,
    dest: Path,
    *,
    size: int,
    sha256: str,
    progress: Progress | None = None,
    client: httpx.Client | None = None,
) -> Path:
    """Download ``url`` to ``dest`` and verify its size and SHA-256.

    Resumes a leftover ``<dest>.part`` with an HTTP Range request. On any mismatch the partial
    file is deleted and ``VerificationError`` is raised. The final rename is atomic.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    with _file_lock(dest.with_name(dest.name + ".lock")):
        if dest.exists() and dest.stat().st_size == size and sha256_file(dest) == sha256.lower():
            return dest
        part = dest.with_name(dest.name + ".part")
        owns_client = client is None
        http = client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30.0))
        try:
            _fetch_into(http, url, part, size, progress)
        finally:
            if owns_client:
                http.close()
        actual_size = part.stat().st_size
        if actual_size != size:
            part.unlink(missing_ok=True)
            raise VerificationError(f"size mismatch for {url}: expected {size}, got {actual_size}")
        actual_hash = sha256_file(part)
        if actual_hash != sha256.lower():
            part.unlink(missing_ok=True)
            raise VerificationError(
                f"SHA-256 mismatch for {url}: expected {sha256.lower()}, got {actual_hash}"
            )
        os.replace(part, dest)
        return dest


def _fetch_into(
    http: httpx.Client, url: str, part: Path, size: int, progress: Progress | None
) -> None:
    offset = part.stat().st_size if part.exists() else 0
    if offset > size:
        part.unlink()
        offset = 0
    if offset == size:
        return
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    try:
        with http.stream("GET", url, headers=headers) as response:
            if response.status_code == 206 and offset:
                mode = "ab"
            elif response.status_code == 200:
                mode = "wb"
                offset = 0
            else:
                raise DownloadError(f"unexpected HTTP status {response.status_code} for {url}")
            done = offset
            with part.open(mode) as out:
                for chunk in response.iter_bytes(_CHUNK):
                    out.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, size)
    except httpx.HTTPError as exc:
        raise DownloadError(f"download failed for {url}: {exc}") from exc
