import hashlib
import threading
from pathlib import Path

import pytest

from http_fixture import serve_bytes
from lecture_transcriber_core.download import (
    DownloadError,
    VerificationError,
    download_verified,
)

PAYLOAD = bytes(range(256)) * 4096  # 1 MiB
SHA = hashlib.sha256(PAYLOAD).hexdigest()


def test_downloads_and_verifies(tmp_path: Path) -> None:
    seen: list[tuple[int, int]] = []
    with serve_bytes(PAYLOAD) as url:
        dest = download_verified(
            url,
            tmp_path / "m.bin",
            size=len(PAYLOAD),
            sha256=SHA,
            progress=lambda d, t: seen.append((d, t)),
        )
    assert dest.read_bytes() == PAYLOAD
    assert not dest.with_name("m.bin.part").exists()
    assert seen[-1] == (len(PAYLOAD), len(PAYLOAD))


def test_size_mismatch_deletes_part(tmp_path: Path) -> None:
    with serve_bytes(PAYLOAD) as url, pytest.raises(VerificationError, match="size"):
        download_verified(url, tmp_path / "m.bin", size=len(PAYLOAD) + 1, sha256=SHA)
    assert not (tmp_path / "m.bin").exists()
    assert not (tmp_path / "m.bin.part").exists()


def test_hash_mismatch_deletes_part(tmp_path: Path) -> None:
    with serve_bytes(PAYLOAD) as url, pytest.raises(VerificationError, match="SHA-256"):
        download_verified(url, tmp_path / "m.bin", size=len(PAYLOAD), sha256="0" * 64)
    assert not (tmp_path / "m.bin").exists()
    assert not (tmp_path / "m.bin.part").exists()


def test_resumes_partial_file_with_range(tmp_path: Path) -> None:
    (tmp_path / "m.bin.part").write_bytes(PAYLOAD[:300_000])
    with serve_bytes(PAYLOAD) as url:
        dest = download_verified(url, tmp_path / "m.bin", size=len(PAYLOAD), sha256=SHA)
    assert dest.read_bytes() == PAYLOAD


def test_restarts_when_server_ignores_range(tmp_path: Path) -> None:
    (tmp_path / "m.bin.part").write_bytes(PAYLOAD[:300_000])
    with serve_bytes(PAYLOAD, support_range=False) as url:
        dest = download_verified(url, tmp_path / "m.bin", size=len(PAYLOAD), sha256=SHA)
    assert dest.read_bytes() == PAYLOAD


def test_dropped_connection_then_retry_resumes(tmp_path: Path) -> None:
    with serve_bytes(PAYLOAD, truncate_at=100_000) as url:
        with pytest.raises((DownloadError, VerificationError)):
            download_verified(url, tmp_path / "m.bin", size=len(PAYLOAD), sha256=SHA)
        dest = download_verified(url, tmp_path / "m.bin", size=len(PAYLOAD), sha256=SHA)
    assert dest.read_bytes() == PAYLOAD


def test_existing_valid_file_is_not_downloaded_again(tmp_path: Path) -> None:
    dest = tmp_path / "m.bin"
    dest.write_bytes(PAYLOAD)
    # Unreachable URL: any network access would fail.
    assert download_verified("http://127.0.0.1:9/x", dest, size=len(PAYLOAD), sha256=SHA) == dest


def test_http_error_status(tmp_path: Path) -> None:
    with pytest.raises(DownloadError):
        download_verified("http://127.0.0.1:9/x", tmp_path / "m.bin", size=1, sha256=SHA)


def test_concurrent_downloads_end_with_one_valid_file(tmp_path: Path) -> None:
    errors: list[BaseException] = []

    def run(url: str) -> None:
        try:
            download_verified(url, tmp_path / "m.bin", size=len(PAYLOAD), sha256=SHA)
        except BaseException as exc:
            errors.append(exc)

    with serve_bytes(PAYLOAD) as url:
        threads = [threading.Thread(target=run, args=(url,)) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    assert not errors
    assert (tmp_path / "m.bin").read_bytes() == PAYLOAD
