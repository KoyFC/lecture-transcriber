import hashlib
import threading
from pathlib import Path

import pytest

from http_fixture import serve_bytes
from lecture_transcriber_core.download import Downloader, DownloadError
from lecture_transcriber_core.remote_file import RemoteFile, VerificationError

PAYLOAD = bytes(range(256)) * 4096  # 1 MiB
GOOD_SHA = hashlib.sha256(PAYLOAD).hexdigest()


def remote_at(url: str, *, size: int = len(PAYLOAD), sha256: str = GOOD_SHA) -> RemoteFile:
    return RemoteFile(url, size, sha256)


@pytest.fixture
def destination(tmp_path: Path) -> Path:
    return tmp_path / "model.bin"


def part_of(destination: Path) -> Path:
    return destination.with_name(destination.name + ".part")


def test_downloads_and_verifies(destination: Path) -> None:
    seen: list[tuple[int, int]] = []
    with serve_bytes(PAYLOAD) as url:
        Downloader().download(remote_at(url), destination, lambda d, t: seen.append((d, t)))
    assert destination.read_bytes() == PAYLOAD
    assert not part_of(destination).exists()
    assert seen[-1] == (len(PAYLOAD), len(PAYLOAD))


def test_size_mismatch_deletes_the_partial_file(destination: Path) -> None:
    with serve_bytes(PAYLOAD) as url, pytest.raises(VerificationError, match="size"):
        Downloader().download(remote_at(url, size=len(PAYLOAD) + 1), destination)
    assert not destination.exists()
    assert not part_of(destination).exists()


def test_hash_mismatch_deletes_the_partial_file(destination: Path) -> None:
    with serve_bytes(PAYLOAD) as url, pytest.raises(VerificationError, match="SHA-256"):
        Downloader().download(remote_at(url, sha256="0" * 64), destination)
    assert not destination.exists()
    assert not part_of(destination).exists()


def test_resumes_a_partial_file_with_a_range_request(destination: Path) -> None:
    part_of(destination).write_bytes(PAYLOAD[:300_000])
    with serve_bytes(PAYLOAD) as url:
        Downloader().download(remote_at(url), destination)
    assert destination.read_bytes() == PAYLOAD


def test_restarts_when_the_server_ignores_range(destination: Path) -> None:
    part_of(destination).write_bytes(PAYLOAD[:300_000])
    with serve_bytes(PAYLOAD, support_range=False) as url:
        Downloader().download(remote_at(url), destination)
    assert destination.read_bytes() == PAYLOAD


def test_oversized_partial_file_is_discarded(destination: Path) -> None:
    part_of(destination).write_bytes(PAYLOAD + b"extra")
    with serve_bytes(PAYLOAD) as url:
        Downloader().download(remote_at(url), destination)
    assert destination.read_bytes() == PAYLOAD


def test_a_dropped_connection_can_be_retried(destination: Path) -> None:
    downloader = Downloader()
    with serve_bytes(PAYLOAD, truncate_at=100_000) as url:
        with pytest.raises((DownloadError, VerificationError)):
            downloader.download(remote_at(url), destination)
        downloader.download(remote_at(url), destination)
    assert destination.read_bytes() == PAYLOAD


def test_a_valid_existing_file_is_not_downloaded_again(destination: Path) -> None:
    destination.write_bytes(PAYLOAD)
    unreachable = remote_at("http://127.0.0.1:9/never")
    assert Downloader().download(unreachable, destination) == destination


def test_unreachable_server_raises_download_error(destination: Path) -> None:
    with pytest.raises(DownloadError):
        Downloader().download(remote_at("http://127.0.0.1:9/never"), destination)


def test_concurrent_downloads_end_with_one_valid_file(destination: Path) -> None:
    errors: list[BaseException] = []

    def download(url: str) -> None:
        try:
            Downloader().download(remote_at(url), destination)
        except BaseException as exc:
            errors.append(exc)

    with serve_bytes(PAYLOAD) as url:
        workers = [threading.Thread(target=download, args=(url,)) for _ in range(4)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
    assert not errors
    assert destination.read_bytes() == PAYLOAD


def test_downloads_send_no_credentials_even_when_the_user_has_some(
    destination: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An expired Hugging Face token must never turn a public download into an HTTP 401."""
    token_file = tmp_path / "token"
    token_file.write_text("hf_expired")
    netrc = tmp_path / "netrc"
    netrc.write_text("machine 127.0.0.1 login user password hf_expired\n")
    monkeypatch.setenv("HF_TOKEN", "hf_expired")
    monkeypatch.setenv("HUGGING_FACE_HUB_TOKEN", "hf_expired")
    monkeypatch.setenv("HF_TOKEN_PATH", str(token_file))
    monkeypatch.setenv("NETRC", str(netrc))
    headers: list[dict[str, str]] = []
    with serve_bytes(PAYLOAD, request_headers=headers) as url:
        Downloader().download(remote_at(url), destination)
    assert headers
    assert all("Authorization" not in sent for sent in headers)
