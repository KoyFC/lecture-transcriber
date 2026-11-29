import hashlib
from pathlib import Path

import pytest

from http_fixture import serve_bytes
from lecture_transcriber_core.models import (
    ModelSpec,
    UnknownModelError,
    ensure_model,
    get_model,
    is_model_installed,
    load_catalog,
    model_path,
)
from lecture_transcriber_core.paths import DATA_DIR_ENV, data_dir

PAYLOAD = b"fake-ggml-model" * 1000


def test_catalog_entries_are_well_formed() -> None:
    catalog = load_catalog()
    assert "tiny.en" in catalog
    for spec in catalog.values():
        assert spec.url.startswith("https://huggingface.co/")
        assert "/resolve/" in spec.url
        assert len(spec.sha256) == 64
        assert spec.size > 0
        assert spec.filename.endswith(".bin")


def test_unknown_model() -> None:
    with pytest.raises(UnknownModelError):
        get_model("nope")


def test_data_dir_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path))
    assert data_dir() == tmp_path


def test_ensure_model_downloads_to_data_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path))
    with serve_bytes(PAYLOAD) as url:
        spec = ModelSpec(
            "fake", "ggml-fake.bin", url, len(PAYLOAD), hashlib.sha256(PAYLOAD).hexdigest()
        )
        assert not is_model_installed(spec)
        path = ensure_model(spec)
    assert path == model_path(spec) == tmp_path / "models" / "ggml-fake.bin"
    assert is_model_installed(spec)
