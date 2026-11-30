import hashlib
import io
import sys
import tarfile
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from http_fixture import serve_bytes
from lecture_transcriber_core.download import Downloader
from lecture_transcriber_core.engine.errors import EngineNotFoundError
from lecture_transcriber_core.engine.locate import EXECUTABLE, OVERRIDE_ENV
from lecture_transcriber_core.engines import EngineStore, ensure_whisper_server, load_engine_catalog
from lecture_transcriber_core.remote_file import RemoteFile


def _tar_gz(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as bundle:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(content), 0o755
            bundle.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        for name, content in files.items():
            bundle.writestr(name, content)
    return buffer.getvalue()


def _store(folder: Path, url: str, archive: bytes) -> EngineStore:
    remote = RemoteFile(url, len(archive), hashlib.sha256(archive).hexdigest())
    return EngineStore(folder, {"linux-cpu": remote}, Downloader(), "linux")


@pytest.mark.parametrize("make_archive", [_tar_gz, _zip])
def test_a_build_is_downloaded_and_unpacked(
    tmp_path: Path, make_archive: Callable[[dict[str, bytes]], bytes]
) -> None:
    archive = make_archive({EXECUTABLE: b"binary", "libggml.so": b"lib"})
    with serve_bytes(archive) as url:
        binary = _store(tmp_path, url, archive).ensure_installed("cpu")
    assert binary == tmp_path / "cpu" / EXECUTABLE
    assert binary.read_bytes() == b"binary"
    assert (tmp_path / "cpu" / "libggml.so").exists()
    assert not list(tmp_path.glob("*.archive")) + list(tmp_path.glob("*.tmp"))
    if sys.platform != "win32" and archive == _tar_gz(
        {EXECUTABLE: b"binary", "libggml.so": b"lib"}
    ):
        assert binary.stat().st_mode & 0o100


def test_an_installed_build_is_not_downloaded_again(tmp_path: Path) -> None:
    archive = _tar_gz({EXECUTABLE: b"binary"})
    with serve_bytes(archive) as url:
        store = _store(tmp_path, url, archive)
        first = store.ensure_installed("cpu")
    assert store.ensure_installed("cpu") == first  # the server is gone: nothing was fetched


def test_a_newer_build_replaces_the_old_one_completely(tmp_path: Path) -> None:
    old = _tar_gz({EXECUTABLE: b"old", "old-only.so": b"x"})
    with serve_bytes(old) as url:
        _store(tmp_path, url, old).ensure_installed("cpu")
    new = _tar_gz({EXECUTABLE: b"new"})
    with serve_bytes(new) as url:
        binary = _store(tmp_path, url, new).ensure_installed("cpu")
    assert binary.read_bytes() == b"new"
    assert not (tmp_path / "cpu" / "old-only.so").exists()


def test_a_missing_variant_is_explained(tmp_path: Path) -> None:
    store = EngineStore(tmp_path, {}, Downloader(), "linux")
    with pytest.raises(EngineNotFoundError, match="no vulkan engine for linux"):
        store.ensure_installed("vulkan")


def test_the_bundled_catalog_has_every_build_for_both_platforms() -> None:
    catalog = load_engine_catalog()
    variants = ("cpu", "vulkan", "openvino")
    assert set(catalog) == {
        f"{os}-{variant}" for os in ("linux", "windows") for variant in variants
    }
    for remote in catalog.values():
        assert remote.url.startswith("https://github.com/KoyFC/lecture-transcriber/releases/")
        assert len(remote.sha256) == 64


def test_the_override_variable_skips_installation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = tmp_path / "mine"
    binary.touch()
    monkeypatch.setenv(OVERRIDE_ENV, str(binary))
    assert ensure_whisper_server("vulkan") == binary


def test_optional_builds_are_listed_installed_and_removed(tmp_path: Path) -> None:
    archive = _tar_gz({EXECUTABLE: b"binary"})
    with serve_bytes(archive) as url:
        remote = RemoteFile(url, len(archive), hashlib.sha256(archive).hexdigest())
        catalog = {"linux-cpu": remote, "linux-openvino": remote, "windows-openvino": remote}
        store = EngineStore(tmp_path, catalog, Downloader(), "linux")
        assert list(store.optional()) == ["openvino"]  # not cpu, and not another platform's
        assert not store.is_installed("openvino")
        store.ensure_installed("openvino")
    assert store.is_installed("openvino")
    store.remove("openvino")
    assert not store.is_installed("openvino")
    store.remove("openvino")  # removing what is not there is not an error
