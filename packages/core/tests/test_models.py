import hashlib
from pathlib import Path

import pytest

from http_fixture import serve_bytes
from lecture_transcriber_core.download import Downloader
from lecture_transcriber_core.models import ModelSpec, ModelStore, UnknownModelError, load_catalog
from lecture_transcriber_core.paths import DATA_DIR_ENV, data_dir, models_dir
from lecture_transcriber_core.remote_file import RemoteFile

PAYLOAD = b"fake-ggml-model" * 1000


def fake_spec(url: str) -> ModelSpec:
    remote = RemoteFile(url, len(PAYLOAD), hashlib.sha256(PAYLOAD).hexdigest())
    return ModelSpec("fake", "ggml-fake.bin", remote)


def test_bundled_catalog_entries_are_well_formed() -> None:
    catalog = load_catalog()
    assert "tiny.en" in catalog
    for spec in catalog.values():
        assert spec.remote.url.startswith("https://huggingface.co/")
        assert "/resolve/" in spec.remote.url
        assert len(spec.remote.sha256) == 64
        assert spec.remote.size > 0
        assert spec.filename.endswith(".bin")


def test_unknown_model_name(tmp_path: Path) -> None:
    store = ModelStore(tmp_path, load_catalog(), Downloader())
    with pytest.raises(UnknownModelError, match="known:"):
        store.spec("nope")


def test_store_installs_a_model_into_its_folder(tmp_path: Path) -> None:
    with serve_bytes(PAYLOAD) as url:
        spec = fake_spec(url)
        store = ModelStore(tmp_path, {"fake": spec}, Downloader())
        assert not store.is_installed(spec)
        path = store.ensure_installed("fake")
    assert path == store.path_of(spec) == tmp_path / "ggml-fake.bin"
    assert store.is_installed(spec)


def test_a_corrupted_installed_model_is_not_reported_as_installed(tmp_path: Path) -> None:
    spec = fake_spec("http://127.0.0.1:9/never")
    store = ModelStore(tmp_path, {"fake": spec}, Downloader())
    store.path_of(spec).write_bytes(b"corrupted")
    assert not store.is_installed(spec)


def test_data_dir_can_be_overridden(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path))
    assert data_dir() == tmp_path
    assert models_dir() == tmp_path / "models"
