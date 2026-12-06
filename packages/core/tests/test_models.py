import hashlib
from pathlib import Path

import pytest

from http_fixture import serve_bytes
from lecture_transcriber_core.download import Downloader
from lecture_transcriber_core.models import (
    VAD_MODEL,
    ModelSpec,
    ModelStore,
    UnknownModelError,
    load_catalog,
)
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
        assert spec.filename.endswith(".bin" if spec.kind == "whisper" else ".onnx")
        for remote in spec.openvino_encoder or ():
            assert "/OpenVINO/whisper-" in remote.url
            assert "/resolve/" in remote.url
            assert len(remote.sha256) == 64
            assert remote.size > 0
    assert catalog["small"].openvino_encoder is not None
    assert catalog[VAD_MODEL].openvino_encoder is None


def test_the_streaming_model_is_a_folder_of_four_pinned_files() -> None:
    spec = load_catalog()["nemotron-3.5-streaming"]
    assert spec.kind == "streaming"
    assert spec.filename == "nemotron-3.5-streaming/encoder.int8.onnx"
    assert [name for name, _ in spec.extra_files] == [
        "decoder.int8.onnx",
        "joiner.int8.onnx",
        "tokens.txt",
    ]
    for remote in (spec.remote, *(remote for _, remote in spec.extra_files)):
        assert "/resolve/" in remote.url
        assert len(remote.sha256) == 64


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


def test_the_openvino_encoder_is_installed_next_to_the_model(tmp_path: Path) -> None:
    with serve_bytes(PAYLOAD) as url:
        remote = fake_spec(url).remote
        spec = ModelSpec("fake", "ggml-fake.bin", remote, openvino_encoder=(remote, remote))
        store = ModelStore(tmp_path, {"fake": spec}, Downloader())
        assert not store.encoder_installed(spec)
        store.ensure_openvino_encoder("fake")
    assert store.encoder_installed(spec)
    assert (tmp_path / "ggml-fake-encoder-openvino.xml").read_bytes() == PAYLOAD
    assert (tmp_path / "ggml-fake-encoder-openvino.bin").read_bytes() == PAYLOAD


def streaming_spec(url: str) -> ModelSpec:
    remote = fake_spec(url).remote
    return ModelSpec(
        "stream",
        "stream/encoder.onnx",
        remote,
        kind="streaming",
        extra_files=(("decoder.onnx", remote), ("tokens.txt", remote)),
    )


def test_a_streaming_model_installs_all_its_files_into_its_folder(tmp_path: Path) -> None:
    with serve_bytes(PAYLOAD) as url:
        spec = streaming_spec(url)
        store = ModelStore(tmp_path, {"stream": spec}, Downloader())
        assert not store.is_installed(spec)
        path = store.ensure_installed("stream")
    assert path == tmp_path / "stream" / "encoder.onnx"
    assert store.is_installed(spec)
    assert (tmp_path / "stream" / "decoder.onnx").read_bytes() == PAYLOAD
    assert (tmp_path / "stream" / "tokens.txt").read_bytes() == PAYLOAD
    assert store.size_of(spec) == 3 * len(PAYLOAD)


def test_a_streaming_model_missing_a_file_is_not_installed(tmp_path: Path) -> None:
    with serve_bytes(PAYLOAD) as url:
        spec = streaming_spec(url)
        store = ModelStore(tmp_path, {"stream": spec}, Downloader())
        store.ensure_installed("stream")
    (tmp_path / "stream" / "tokens.txt").write_bytes(b"corrupted")
    assert not store.is_installed(spec)


def test_a_model_without_an_encoder_has_nothing_to_install(tmp_path: Path) -> None:
    spec = fake_spec("http://127.0.0.1:9/never")
    store = ModelStore(tmp_path, {"fake": spec}, Downloader())
    store.ensure_openvino_encoder("fake")
    assert not store.encoder_installed(spec)


def test_data_dir_can_be_overridden(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path))
    assert data_dir() == tmp_path
    assert models_dir() == tmp_path / "models"
