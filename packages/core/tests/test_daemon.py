import json
import os
import shutil
import subprocess
import sys
import threading
import time
import wave
from collections.abc import Iterator
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pytest

from lecture_transcriber_core.audio import SAMPLE_RATE
from lecture_transcriber_core.audio.capture import FileSource
from lecture_transcriber_core.daemon import Daemon
from lecture_transcriber_core.download import Downloader
from lecture_transcriber_core.engine.client import Segment
from lecture_transcriber_core.engine.launch import prepare_engine
from lecture_transcriber_core.engines import EngineStore
from lecture_transcriber_core.index import Index
from lecture_transcriber_core.models import VAD_MODEL, ModelSpec, ModelStore
from lecture_transcriber_core.paths import DATA_DIR_ENV
from lecture_transcriber_core.recordings import Recording, RecordingStore
from lecture_transcriber_core.remote_file import RemoteFile, sha256_of
from lecture_transcriber_core.settings import Settings
from lecture_transcriber_core.subjects import DEFAULT_COLOR, SubjectStore

FAKE_SERVER = [sys.executable, str(Path(__file__).with_name("fake_whisper_server.py"))]


def _spec(folder: Path, name: str) -> ModelSpec:
    path = folder / f"{name}.bin"
    path.write_bytes(name.encode())
    return ModelSpec(
        name, path.name, RemoteFile("http://unused", path.stat().st_size, sha256_of(path))
    )


def _streaming_spec(folder: Path) -> ModelSpec:
    """A streaming model: four small files in a folder of its own."""
    (folder / "stream").mkdir()
    remotes = {}
    for name in ("encoder.int8.onnx", "decoder.int8.onnx", "tokens.txt"):
        path = folder / "stream" / name
        path.write_bytes(name.encode())
        remotes[name] = RemoteFile("http://unused", path.stat().st_size, sha256_of(path))
    extra = tuple((name, remote) for name, remote in remotes.items() if name != "encoder.int8.onnx")
    return ModelSpec(
        "stream",
        "stream/encoder.int8.onnx",
        remotes["encoder.int8.onnx"],
        kind="streaming",
        extra_files=extra,
    )


def _write_wav(path: Path, seconds: int) -> None:
    samples = np.random.default_rng(0).integers(-8000, 8000, seconds * SAMPLE_RATE)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(samples.astype(np.int16).tobytes())


@pytest.fixture
def audio_file(tmp_path: Path) -> Path:
    path = tmp_path / "input.wav"
    _write_wav(path, 25)
    return path


class Harness:
    def __init__(self, tmp_path: Path, audio_file: Path, streaming: bool = False) -> None:
        self.messages: list[dict[str, Any]] = []
        folder = tmp_path / "models"
        folder.mkdir(exist_ok=True)
        specs = {name: _spec(folder, name) for name in ("small", "tiny", VAD_MODEL)}
        if streaming:
            specs["stream"] = _streaming_spec(folder)
        self.daemon = Daemon(
            self.messages.append,
            RecordingStore(tmp_path / "recordings"),
            ModelStore(folder, specs, Downloader()),
            Index(tmp_path / "index.sqlite3"),
            SubjectStore(tmp_path / "subjects.json"),
            command_for=lambda variant: [*FAKE_SERVER, f"--build-{variant}"],
            open_source=lambda _recording, _device: FileSource(audio_file, speed=1000),
            engine_store=EngineStore(tmp_path / "engines", {}, Downloader(), "linux"),
        )

    def call(self, cmd: str, **args: Any) -> dict[str, Any]:
        self.daemon.handle({"id": 1, "cmd": cmd, "args": args})
        return self.wait_for(lambda m: m.get("id") == 1)

    def wait_for(self, matches: Any, timeout_s: float = 30) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            for message in list(self.messages):
                if matches(message):
                    self.messages.remove(message)
                    return message
            time.sleep(0.02)
        raise AssertionError(f"no matching message in {self.messages}")

    def wait_for_status(self, status: str) -> None:
        self.wait_for(lambda m: m.get("event") == "status" and m["status"] == status)


@pytest.fixture
def harness(tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Harness]:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    harness = Harness(tmp_path, audio_file)
    yield harness
    harness.daemon.shutdown()


@pytest.fixture
def streaming_harness(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Harness]:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    harness = Harness(tmp_path, audio_file, streaming=True)
    yield harness
    harness.daemon.shutdown()


def test_an_unknown_command_is_an_error_reply(harness: Harness) -> None:
    reply = harness.call("nope")
    assert reply["ok"] is False
    assert "nope" in reply["error"]


def test_settings_are_saved_and_bad_ones_rejected(harness: Harness) -> None:
    reply = harness.call("settings.set", language="es", model="small")
    assert reply["result"]["language"] == "es"
    assert harness.call("settings.get")["result"]["model"] == "small"
    assert harness.call("settings.set", device="tpu")["ok"] is False


def test_setup_status_reports_what_is_installed(harness: Harness) -> None:
    status = harness.call("setup.status")["result"]
    assert status["engine_installed"] is True
    assert status["model_installed"] is False  # no model chosen yet
    harness.call("settings.set", model="small")
    assert harness.call("setup.status")["result"]["model_installed"] is True


def test_engines_list_is_empty_while_no_optional_build_is_published(harness: Harness) -> None:
    assert harness.call("engines.list")["result"] == []
    assert harness.call("engines.install", variant="openvino")["ok"] is False
    assert harness.call("engines.remove", variant="openvino")["ok"] is False


def test_gpus_are_listed_once_the_model_is_installed(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_PRINT_FILE", str(Path(__file__).parent / "data/vulkan_devices.log"))
    assert harness.call("devices.gpus")["result"] == []  # no model chosen yet
    harness.call("settings.set", model="small")
    gpus = harness.call("devices.gpus")["result"]
    assert [g["intel"] for g in gpus] == [True, False]
    assert [g["integrated"] for g in gpus] == [True, False]


def test_models_list_hides_the_voice_activity_model(harness: Harness) -> None:
    names = [model["name"] for model in harness.call("models.list")["result"]]
    assert names == ["small", "tiny"]


def test_a_model_that_is_not_in_use_can_be_removed(harness: Harness, tmp_path: Path) -> None:
    harness.call("settings.set", model="small")
    assert harness.call("models.remove", name="tiny")["ok"]
    assert not (tmp_path / "models" / "ggml-tiny.bin").exists()
    listed = {m["name"]: m for m in harness.call("models.list")["result"]}
    assert listed["tiny"]["installed"] is False
    assert listed["small"]["installed"] is True


def test_a_model_in_use_is_not_removed(harness: Harness) -> None:
    harness.call("settings.set", model="small", live_model="tiny")
    for name in ("small", "tiny"):
        reply = harness.call("models.remove", name=name)
        assert reply["ok"] is False
        assert "in use" in reply["error"]


def test_the_voice_activity_model_is_not_removed(harness: Harness) -> None:
    reply = harness.call("models.remove", name=VAD_MODEL)
    assert reply["ok"] is False
    assert "always needed" in reply["error"]


def test_models_list_tells_which_setting_uses_each_model(harness: Harness) -> None:
    harness.call("settings.set", model="small", live_model="tiny")
    uses = {m["name"]: m["in_use"] for m in harness.call("models.list")["result"]}
    assert uses == {"small": "model", "tiny": "live_model"}


def test_removing_a_streaming_model_deletes_its_folder(
    streaming_harness: Harness, tmp_path: Path
) -> None:
    assert streaming_harness.call("models.remove", name="stream")["ok"]
    assert not (tmp_path / "models" / "stream").exists()


class FakeRecognizer:
    """Stands in for the streaming recognizer: hears "Hi" and ends the phrase a block later."""

    created: ClassVar[list[tuple[Path, str]]] = []

    def __init__(self, folder: Path, language: str) -> None:
        self.created.append((folder, language))
        self._blocks = 0

    def push(self, block: Any) -> tuple[str, Segment | None]:
        self._blocks += 1
        if self._blocks == 1:
            return "Hi", None
        return "", Segment(0.0, 0.2, "Hi.") if self._blocks == 2 else None

    def finish(self) -> Segment | None:
        return None


def test_models_list_tells_streaming_models_apart(streaming_harness: Harness) -> None:
    listed = {m["name"]: m for m in streaming_harness.call("models.list")["result"]}
    assert listed["small"]["kind"] == "whisper"
    assert listed["stream"]["kind"] == "streaming"
    assert listed["stream"]["size"] == len("encoder.int8.onnxdecoder.int8.onnxtokens.txt")
    assert listed["stream"]["installed"] is True


def test_a_streaming_model_can_only_be_the_live_model(streaming_harness: Harness) -> None:
    reply = streaming_harness.call("settings.set", model="stream")
    assert reply["ok"] is False
    assert "live model" in reply["error"]
    assert streaming_harness.call("settings.set", model="small", live_model="stream")["ok"]


def test_a_streaming_live_model_gives_the_live_text_without_whisper(
    streaming_harness: Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("lecture_transcriber_core.daemon.StreamingRecognizer", FakeRecognizer)
    monkeypatch.setattr(FakeRecognizer, "created", [])
    monkeypatch.setenv("FAKE_COUNT_FILE", str(tmp_path / "count"))
    streaming_harness.call(
        "settings.set", model="small", live_model="stream", language="es", device="cpu"
    )
    streaming_harness.call("record.start")
    streaming_harness.wait_for(lambda m: m.get("event") == "partial" and m["text"] == "Hi")
    segment = streaming_harness.wait_for(lambda m: m.get("event") == "segment")
    streaming_harness.call("record.stop")

    assert segment["text"] == "Hi."
    assert FakeRecognizer.created == [(tmp_path / "models" / "stream", "es")]
    assert not (tmp_path / "count").exists()  # whisper-server was not asked for live text


def test_a_mixed_language_and_the_vocabulary_belong_to_the_recording(
    streaming_harness: Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("lecture_transcriber_core.daemon.StreamingRecognizer", FakeRecognizer)
    monkeypatch.setattr(FakeRecognizer, "created", [])
    streaming_harness.call(
        "settings.set",
        model="small",
        live_model="stream",
        language="es+en",
        vocabulary="overfitting",
        device="cpu",
    )
    recording_id = streaming_harness.call("record.start")["result"]["id"]
    streaming_harness.call("settings.set", language="fr", vocabulary="")  # later changes
    streaming_harness.call("record.stop")

    meta = streaming_harness.call("recording.get", id=recording_id)["result"]["meta"]
    assert (meta["language"], meta["vocabulary"]) == ("es+en", "overfitting")
    assert FakeRecognizer.created == [(tmp_path / "models" / "stream", "auto")]


def test_the_vocabulary_of_the_subject_comes_before_the_general_one(
    streaming_harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("lecture_transcriber_core.daemon.StreamingRecognizer", FakeRecognizer)
    streaming_harness.call(
        "settings.set", model="small", live_model="stream", vocabulary="dataset, GPU", device="cpu"
    )
    subject = streaming_harness.call("subjects.create", name="AI")["result"]["id"]
    streaming_harness.call("subjects.update", id=subject, vocabulary="overfitting, dataset")

    with_subject = streaming_harness.call("record.start", subject=subject)["result"]["id"]
    streaming_harness.call("record.stop")
    without = streaming_harness.call("record.start")["result"]["id"]
    streaming_harness.call("record.stop")

    def vocabulary(id: str) -> str:
        return streaming_harness.call("recording.get", id=id)["result"]["meta"]["vocabulary"]

    assert vocabulary(with_subject) == "overfitting, dataset, GPU"
    assert vocabulary(without) == "dataset, GPU"


def test_a_streaming_live_model_that_is_not_installed_falls_back_to_whisper(
    streaming_harness: Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("lecture_transcriber_core.daemon.StreamingRecognizer", FakeRecognizer)
    monkeypatch.setattr(FakeRecognizer, "created", [])
    (tmp_path / "models" / "stream" / "tokens.txt").unlink()
    streaming_harness.call(
        "settings.set", model="small", live_model="stream", language="en", device="cpu"
    )
    streaming_harness.call("record.start")
    segment = streaming_harness.wait_for(lambda m: m.get("event") == "segment")
    streaming_harness.call("record.stop")

    assert segment["text"] == "Hello world."
    assert FakeRecognizer.created == []


def test_recording_needs_a_chosen_model(harness: Harness) -> None:
    reply = harness.call("record.start")
    assert reply["ok"] is False
    assert "model" in reply["error"]


def test_the_microphone_changes_while_recording_and_a_failure_keeps_the_old_one(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    switched: list[str | None] = []

    def switch(_live: object, device: str | None) -> None:
        if device == "broken":
            raise OSError("cannot open")
        switched.append(device)

    monkeypatch.setattr("lecture_transcriber_core.daemon.LiveRecording.switch_microphone", switch)
    harness.call("settings.set", model="small", language="en", device="cpu")
    harness.call("settings.set", microphone="Before")
    assert switched == []  # nothing is recording yet
    harness.call("record.start")
    assert harness.call("settings.set", microphone="USB")["ok"] is True
    assert harness.call("settings.set", language="es")["ok"] is True  # not a microphone change
    assert harness.call("settings.set", microphone="broken")["ok"] is False
    assert switched == ["USB"]
    assert harness.call("settings.get")["result"]["microphone"] == "USB"
    harness.call("record.stop")


def _stop_and_queue(harness: Harness) -> str:
    recording_id = harness.call("record.stop")["result"]["id"]
    assert harness.call("recording.retry", id=recording_id)["ok"] is True
    return recording_id


def test_record_then_stop_leaves_a_finished_transcript(harness: Harness) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    recording_id = harness.call("record.start", title="Class")["result"]["id"]
    assert harness.call("record.start")["ok"] is False  # one at a time
    harness.wait_for(lambda m: m.get("event") == "segment")
    assert harness.call("record.stop")["result"] == {"id": recording_id, "title": "Class"}
    assert harness.call("recording.get", id=recording_id)["result"]["meta"]["status"] == "pending"
    assert harness.call("queue.list")["result"]["items"] == []
    assert harness.call("recording.retry", id=recording_id)["ok"] is True
    harness.wait_for_status("done")
    result = harness.call("recording.get", id=recording_id)["result"]
    assert result["meta"]["status"] == "done"
    assert result["meta"]["title"] == "Class"
    assert result["segments"]
    listed = harness.call("recordings.list")["result"]
    assert [entry["id"] for entry in listed] == [recording_id]


def test_recordings_left_unfinished_by_a_crash_are_transcribed_on_start(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    settings = Settings()
    settings.update({"model": "small", "device": "cpu", "language": "en"})
    settings.save()
    stuck = RecordingStore(tmp_path / "recordings").create("Stuck", "mic")  # status: recording
    shutil.copy(audio_file, stuck.wav_path)

    harness = Harness(tmp_path, audio_file)
    try:
        harness.wait_for_status("done")
        assert Recording(stuck.folder).meta.status == "done"
    finally:
        harness.daemon.shutdown()


def test_unfinished_recordings_fail_when_there_is_no_model_to_transcribe_them(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    stuck = RecordingStore(tmp_path / "recordings").create("Stuck", "mic")

    harness = Harness(tmp_path, audio_file)
    harness.wait_for_status("failed")
    harness.daemon.shutdown()

    meta = Recording(stuck.folder).meta
    assert (meta.status, meta.error) == ("failed", "choose a model first")


def test_the_live_text_can_use_a_faster_model_than_the_final_pass(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    prepared: list[str] = []

    def spy(device: str, model: Path, vad: Path, command_for: Any) -> Any:
        prepared.append(model.stem)
        return prepare_engine(device, model, vad, command_for)

    monkeypatch.setattr("lecture_transcriber_core.daemon.prepare_engine", spy)
    harness.call("settings.set", model="small", live_model="tiny", device="cpu")
    harness.call("record.start")
    harness.wait_for(lambda m: m.get("event") == "segment")
    _stop_and_queue(harness)
    harness.wait_for_status("done")

    assert prepared == ["small", "tiny", "small"]  # the final pass launches when it is queued


def test_a_recording_is_listed_as_soon_as_it_starts_and_can_be_searched_when_done(
    harness: Harness,
) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    recording_id = harness.call("record.start", title="Class")["result"]["id"]
    listed = harness.call("recordings.list")["result"]
    assert [(r["id"], r["status"]) for r in listed] == [(recording_id, "recording")]
    harness.wait_for(lambda m: m.get("event") == "segment")
    _stop_and_queue(harness)
    harness.wait_for_status("done")
    text = harness.call("recording.get", id=recording_id)["result"]["segments"][0]["text"]
    word = text.split()[0].strip(".,").lower()
    hits = harness.daemon._index.search(word)  # pyright: ignore[reportPrivateUsage]
    assert hits
    assert {hit.recording_id for hit in hits} == {recording_id}


def test_the_list_survives_a_restart_and_a_deleted_index(harness: Harness, tmp_path: Path) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    recording_id = harness.call("import", path=str(tmp_path / "input.wav"))["result"]["id"]
    harness.wait_for_status("done")
    before = harness.call("recordings.list")["result"]
    harness.daemon.shutdown()
    (tmp_path / "index.sqlite3").unlink()
    again = Harness(tmp_path, tmp_path / "input.wav")
    assert again.call("recordings.list")["result"] == before
    assert before[0]["id"] == recording_id
    again.daemon.shutdown()


def test_subjects_are_created_renamed_and_deleted(harness: Harness) -> None:
    created = harness.call("subjects.create", name="Biology")["result"]
    assert created["color"] == DEFAULT_COLOR
    harness.call("subjects.update", id=created["id"], name="Chemistry", color=None)
    assert harness.call("subjects.list")["result"] == [
        {"id": created["id"], "name": "Chemistry", "color": None, "vocabulary": ""}
    ]
    assert harness.call("subjects.create", name="chemistry")["ok"] is False
    assert harness.call("subjects.delete", id=created["id"])["ok"] is True
    assert harness.call("subjects.list")["result"] == []


def test_a_recording_gets_its_subject_when_it_starts(harness: Harness, audio_file: Path) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    subject = harness.call("subjects.create", name="Physics", color="#112233")["result"]
    assert harness.call("import", path=str(audio_file), subject="nope")["ok"] is False
    assert harness.call("record.start", subject="nope")["ok"] is False
    harness.call("import", path=str(audio_file), subject=subject["id"])
    harness.wait_for_status("done")
    [listed] = harness.call("recordings.list")["result"]
    assert (listed["subject"], listed["subject_name"], listed["subject_color"]) == (
        subject["id"],
        "Physics",
        "#112233",
    )


def test_a_subject_set_during_the_final_pass_is_not_overwritten(
    harness: Harness, audio_file: Path
) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    subject = harness.call("subjects.create", name="Physics")["result"]
    recording_id = harness.call("import", path=str(audio_file))["result"]["id"]
    reply = harness.call("recording.set_subject", id=recording_id, subject=subject["id"])
    assert reply["ok"] is True
    harness.wait_for_status("done")
    on_disk = harness.daemon._recordings.get(recording_id)  # pyright: ignore[reportPrivateUsage]
    assert on_disk.meta.subject == subject["id"]
    assert on_disk.meta.status == "done"


def test_deleting_a_subject_frees_its_recordings(harness: Harness, audio_file: Path) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    subject = harness.call("subjects.create", name="Physics")["result"]
    recording_id = harness.call("import", path=str(audio_file), subject=subject["id"])["result"][
        "id"
    ]
    harness.wait_for_status("done")
    harness.call("subjects.delete", id=subject["id"])
    [listed] = harness.call("recordings.list")["result"]
    assert listed["subject"] is None
    on_disk = harness.daemon._recordings.get(recording_id)  # pyright: ignore[reportPrivateUsage]
    assert on_disk.meta.subject is None


def test_the_list_can_be_filtered_and_colors_turned_off(harness: Harness, audio_file: Path) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    subject = harness.call("subjects.create", name="Physics", color="#112233")["result"]
    harness.call("import", path=str(audio_file), subject=subject["id"])
    harness.wait_for_status("done")
    harness.call("import", path=str(audio_file))
    harness.wait_for_status("done")
    assert len(harness.call("recordings.list")["result"]) == 2
    [only] = harness.call("recordings.list", subject=subject["id"])["result"]
    assert only["subject"] == subject["id"]
    [free] = harness.call("recordings.list", unassigned=True)["result"]
    assert free["subject"] is None
    harness.call("settings.set", subject_colors=False)
    [plain] = harness.call("recordings.list", subject=subject["id"])["result"]
    assert (plain["subject_name"], plain["subject_color"]) == ("Physics", None)


def test_search_finds_transcribed_words_and_can_be_limited_to_a_subject(
    harness: Harness, audio_file: Path
) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    subject = harness.call("subjects.create", name="Physics", color="#112233")["result"]
    mine = harness.call("import", path=str(audio_file), subject=subject["id"])["result"]["id"]
    harness.wait_for_status("done")
    harness.call("import", path=str(audio_file))
    harness.wait_for_status("done")
    text = harness.call("recording.get", id=mine)["result"]["segments"][0]["text"]
    word = text.split()[0].strip(".,")
    everywhere = harness.call("search", query=word.upper())["result"]
    assert len(everywhere) >= 2
    limited = harness.call("search", query=word, subject=subject["id"])["result"]
    assert {hit["id"] for hit in limited} == {mine}
    unassigned = harness.call("search", query=word, unassigned=True)["result"]
    assert mine not in {hit["id"] for hit in unassigned}
    assert limited[0]["subject_color"] == "#112233"
    assert "\x02" in limited[0]["text"]
    assert harness.call("search", query="  ")["result"] == []


def test_export_writes_the_transcript(harness: Harness, tmp_path: Path) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    recording_id = harness.call("record.start")["result"]["id"]
    harness.wait_for(lambda m: m.get("event") == "segment")
    _stop_and_queue(harness)
    harness.wait_for_status("done")
    target = tmp_path / "out.srt"
    assert harness.call("export", id=recording_id, format="srt", path=str(target))["ok"] is True
    assert "-->" in target.read_text(encoding="utf-8")


def test_import_transcribes_a_file(harness: Harness, audio_file: Path) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    recording_id = harness.call("import", path=str(audio_file))["result"]["id"]
    harness.wait_for_status("done")
    meta = harness.call("recording.get", id=recording_id)["result"]["meta"]
    assert meta["source"] == "import"
    assert meta["status"] == "done"


def test_importing_a_missing_file_fails(harness: Harness, tmp_path: Path) -> None:
    harness.call("settings.set", model="small")
    assert harness.call("import", path=str(tmp_path / "missing.wav"))["ok"] is False


def test_shutdown_saves_the_recording_in_progress(harness: Harness) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    recording_id = harness.call("record.start")["result"]["id"]
    harness.wait_for(lambda m: m.get("event") == "segment")
    harness.daemon.shutdown()
    recording = harness.daemon._recordings.get(recording_id)  # pyright: ignore[reportPrivateUsage]
    assert isinstance(recording, Recording)
    assert recording.wav_path.stat().st_size > 44


def test_a_recording_cut_short_by_closing_the_app_is_transcribed_on_the_next_start(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    first = Harness(tmp_path, audio_file)
    first.call("settings.set", model="small", language="en", device="cpu")
    recording_id = first.call("record.start")["result"]["id"]
    first.wait_for(lambda m: m.get("event") == "segment")
    first.daemon.shutdown()

    second = Harness(tmp_path, audio_file)
    try:
        second.wait_for_status("done")
        assert second.call("recording.get", id=recording_id)["result"]["meta"]["status"] == "done"
    finally:
        second.daemon.shutdown()


def test_the_process_answers_over_standard_streams(tmp_path: Path) -> None:
    env = {**os.environ, DATA_DIR_ENV: str(tmp_path)}
    process = subprocess.run(
        [sys.executable, "-m", "lecture_transcriber_core.daemon"],
        input='{"id": 3, "cmd": "settings.get", "args": {}}\nnot json\n',
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=True,
    )
    lines = [json.loads(line) for line in process.stdout.splitlines()]
    assert lines[0]["id"] == 3
    assert lines[0]["ok"] is True
    assert lines[1]["event"] == "error"


def test_a_waiting_recording_can_be_left_out_of_the_queue_and_queued_again(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = threading.Event()

    def slow_final_pass(
        recording: Recording, make: Any, language: str, emit: Any, vocabulary: str
    ) -> None:
        gate.wait(10)
        recording.meta.status = "done"
        recording.save_meta()

    monkeypatch.setattr("lecture_transcriber_core.daemon.final_pass", slow_final_pass)
    harness.call("settings.set", model="small", device="cpu")
    ids = []
    for _ in range(2):
        harness.call("record.start")
        ids.append(_stop_and_queue(harness))
    first, second = ids
    running = harness.call("queue.list")["result"]
    assert [(i["id"], i["state"]) for i in running["items"]] == [
        (first, "running"),
        (second, "waiting"),
    ]
    assert harness.call("queue.remove", id=first)["ok"] is False  # the running one stays

    assert harness.call("queue.remove", id=second)["ok"] is True
    state = harness.call("queue.list")["result"]
    assert [i["id"] for i in state["items"]] == [first]
    [left_out] = state["pending"]
    assert (left_out["id"], left_out["title"]) == (second, "Recording")
    assert {"created", "duration_s", "subject", "subject_name", "subject_color"} <= left_out.keys()
    assert {"created", "duration_s"} <= state["items"][0].keys()
    assert harness.call("recording.get", id=second)["result"]["meta"]["status"] == "pending"

    assert harness.call("recording.retry", id=second)["ok"] is True
    state = harness.call("queue.list")["result"]
    assert [i["id"] for i in state["items"]] == [first, second]
    assert state["pending"] == []

    gate.set()
    harness.wait_for_status("done")


def test_the_queue_order_setting_decides_where_new_recordings_go_at_once(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = threading.Event()

    def slow_final_pass(
        recording: Recording, make: Any, language: str, emit: Any, vocabulary: str
    ) -> None:
        gate.wait(10)
        recording.meta.status = "done"
        recording.save_meta()

    monkeypatch.setattr("lecture_transcriber_core.daemon.final_pass", slow_final_pass)
    harness.call("settings.set", model="small", device="cpu")
    ids = []
    for order in (None, None, "newest_first"):
        if order:
            harness.call("settings.set", queue_order=order)
        harness.call("record.start")
        ids.append(_stop_and_queue(harness))
    first, second, third = ids

    items = harness.call("queue.list")["result"]["items"]
    assert [i["id"] for i in items] == [first, third, second]  # the third one jumped the second

    gate.set()
    harness.wait_for_status("done")


def test_the_queue_can_be_held_and_released(harness: Harness) -> None:
    assert harness.call("queue.hold")["ok"] is True
    assert harness.call("queue.release")["ok"] is True


def test_a_recording_left_out_of_the_queue_stays_out_when_the_daemon_restarts(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    left_out = RecordingStore(tmp_path / "recordings").create("Left out", "mic")
    left_out.meta.status = "pending"
    left_out.save_meta()

    harness = Harness(tmp_path, audio_file)
    state = harness.call("queue.list")["result"]
    harness.daemon.shutdown()

    assert state["items"] == []
    assert [p["id"] for p in state["pending"]] == [left_out.meta.id]


def _hold_final_passes(monkeypatch: pytest.MonkeyPatch) -> threading.Event:
    gate = threading.Event()

    def slow_final_pass(
        recording: Recording, make: Any, language: str, emit: Any, vocabulary: str
    ) -> None:
        gate.wait(10)
        recording.meta.status = "done"
        recording.save_meta()

    monkeypatch.setattr("lecture_transcriber_core.daemon.final_pass", slow_final_pass)
    return gate


def _record_twice(harness: Harness) -> tuple[str, str]:
    harness.call("settings.set", model="small", device="cpu")
    ids: list[str] = []
    for _ in range(2):
        harness.call("record.start")
        ids.append(_stop_and_queue(harness))
    first, second = ids
    return first, second


def test_a_recording_can_be_renamed_also_while_it_waits(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = _hold_final_passes(monkeypatch)
    _first, second = _record_twice(harness)
    assert harness.call("recording.rename", id=second, title="  ")["ok"] is False
    assert harness.call("recording.rename", id=second, title=" Physics ")["ok"] is True
    titles = {i["id"]: i["title"] for i in harness.call("queue.list")["result"]["items"]}
    assert titles[second] == "Physics"
    gate.set()
    harness.wait_for_status("done")
    harness.wait_for_status("done")
    listed = {r["id"]: r["title"] for r in harness.call("recordings.list")["result"]}
    assert listed[second] == "Physics"  # the final pass did not bring back the old title


def test_a_waiting_recording_is_deleted_and_leaves_the_queue(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = _hold_final_passes(monkeypatch)
    first, second = _record_twice(harness)
    assert harness.call("recording.delete", id=first)["ok"] is False  # it is transcribing
    assert harness.call("recording.delete", id=second)["ok"] is True
    assert [i["id"] for i in harness.call("queue.list")["result"]["items"]] == [first]
    assert [r["id"] for r in harness.call("recordings.list")["result"]] == [first]
    gate.set()
    harness.wait_for_status("done")


def test_the_recording_in_progress_cannot_be_deleted_but_the_previous_one_can(
    harness: Harness, audio_file: Path
) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    old = harness.call("import", path=str(audio_file))["result"]["id"]
    harness.wait_for_status("done")
    live = harness.call("record.start")["result"]["id"]
    assert harness.call("recording.delete", id=live)["ok"] is False
    assert harness.call("recording.delete", id=old)["ok"] is True
    _stop_and_queue(harness)
    harness.wait_for_status("done")
    assert [r["id"] for r in harness.call("recordings.list")["result"]] == [live]


def test_deleting_a_recording_removes_its_files_and_search_hits(
    harness: Harness, audio_file: Path
) -> None:
    harness.call("settings.set", model="small", language="en", device="cpu")
    recording = harness.call("import", path=str(audio_file))["result"]["id"]
    harness.wait_for_status("done")
    text = harness.call("recording.get", id=recording)["result"]["segments"][0]["text"]
    word = text.split()[0].strip(".,")
    assert harness.call("search", query=word)["result"]
    assert harness.call("recording.delete", id=recording)["ok"] is True
    assert harness.call("recordings.list")["result"] == []
    assert harness.call("search", query=word)["result"] == []
    assert not (harness.daemon._recordings._root / recording).exists()  # pyright: ignore[reportPrivateUsage]
