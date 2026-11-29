import json
import sys
import wave
from functools import partial
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from lecture_transcriber_core.audio import SAMPLE_RATE
from lecture_transcriber_core.audio.capture import FileSource
from lecture_transcriber_core.engine.errors import EngineUnavailableError
from lecture_transcriber_core.engine.process import EngineProcess
from lecture_transcriber_core.recorder import LiveRecording, final_pass, level_db, read_samples
from lecture_transcriber_core.recordings import Recording, RecordingStore
from lecture_transcriber_core.transcription.chunker import Chunk

FAKE_SERVER = [sys.executable, str(Path(__file__).with_name("fake_whisper_server.py"))]
SECONDS = 65  # three chunks


@pytest.fixture
def audio_file(tmp_path: Path) -> Path:
    samples = np.random.default_rng(0).integers(-8000, 8000, SECONDS * SAMPLE_RATE).astype(np.int16)
    path = tmp_path / "input.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(samples.tobytes())
    return path


def _record(tmp_path: Path, audio_file: Path) -> tuple[Recording, list[dict[str, Any]]]:
    events: list[dict[str, Any]] = []
    recording = RecordingStore(tmp_path / "recordings").create("Test", "mic")
    live = LiveRecording(
        FileSource(audio_file, speed=1000),
        recording,
        partial(EngineProcess, FAKE_SERVER, tmp_path / "model.bin"),
        "en",
        events.append,
    )
    live.start()
    live.wait()
    live.stop(drain=True)
    return Recording(recording.folder), events


def _entries(recording: Recording) -> list[tuple[float, float]]:
    lines = (recording.folder / "live.jsonl").read_text().splitlines()
    return [(entry["start"], entry["end"]) for entry in map(json.loads, lines)]


def test_audio_is_saved_exactly_and_every_chunk_is_transcribed(
    tmp_path: Path, audio_file: Path
) -> None:
    recording, events = _record(tmp_path, audio_file)

    with wave.open(str(audio_file)) as expected, wave.open(str(recording.wav_path)) as saved:
        assert saved.readframes(saved.getnframes()) == expected.readframes(expected.getnframes())
    entries = _entries(recording)
    assert len(entries) == 3
    assert entries[0][0] == 0.0
    assert entries[-1][1] == SECONDS
    assert all(a[1] == b[0] for a, b in pairwise(entries))
    assert recording.meta.status == "transcribing"
    assert recording.meta.duration_s == SECONDS
    kinds = {event["event"] for event in events}
    assert {"level", "segment", "engine"} <= kinds
    assert [e["text"] for e in events if e["event"] == "segment"] == ["Hello world."] * 3


def test_an_engine_crash_loses_nothing(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_COUNT_FILE", str(tmp_path / "count"))
    monkeypatch.setenv("FAKE_CRASH_REQUESTS", "2")
    recording, events = _record(tmp_path, audio_file)

    assert len(_entries(recording)) == 3
    assert {"event": "engine", "state": "restarted"} in events


def test_a_dead_engine_pauses_the_live_transcript_but_not_the_recording(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_COUNT_FILE", str(tmp_path / "count"))
    monkeypatch.setenv("FAKE_CRASH_REQUESTS", "1,2,3,4,5,6")
    recording, events = _record(tmp_path, audio_file)

    assert recording.meta.duration_s == SECONDS
    assert recording.wav_path.stat().st_size == 44 + SECONDS * SAMPLE_RATE * 2
    assert not (recording.folder / "live.jsonl").exists()
    assert any(e.get("state") == "unavailable" for e in events)


def test_read_samples_returns_the_requested_range(tmp_path: Path, audio_file: Path) -> None:
    with wave.open(str(audio_file)) as wav:
        everything = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
    chunk = Chunk(SAMPLE_RATE, 3 * SAMPLE_RATE)
    assert np.array_equal(read_samples(audio_file, chunk), everything[chunk.start : chunk.end])


def test_level_is_in_decibels_relative_to_full_scale() -> None:
    assert level_db(np.zeros(100, dtype=np.int16)) == -90.0
    assert level_db(np.full(100, 16384, dtype=np.int16)) == pytest.approx(-6.02, abs=0.01)


def test_final_pass_saves_the_transcript_and_marks_the_recording_done(
    tmp_path: Path, audio_file: Path
) -> None:
    recording, _ = _record(tmp_path, audio_file)
    events: list[dict[str, Any]] = []

    final_pass(
        recording, partial(EngineProcess, FAKE_SERVER, tmp_path / "m.bin"), "en", events.append
    )

    saved = Recording(recording.folder)
    assert saved.meta.status == "done"
    assert [s.text for s in saved.segments()] == ["Hello world."] * 3
    progress = [e for e in events if e["event"] == "progress"]
    assert progress[-1]["done"] == progress[-1]["total"] == SECONDS
    assert all(e["final"] for e in events if e["event"] == "segment")


def test_final_pass_marks_the_recording_failed_when_the_engine_is_dead(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recording, _ = _record(tmp_path, audio_file)
    monkeypatch.setenv("FAKE_COUNT_FILE", str(tmp_path / "count2"))
    monkeypatch.setenv("FAKE_CRASH_REQUESTS", "1,2,3,4,5,6")

    with pytest.raises(EngineUnavailableError):
        final_pass(recording, partial(EngineProcess, FAKE_SERVER, tmp_path / "m.bin"), "en", print)

    saved = Recording(recording.folder)
    assert saved.meta.status == "failed"
    assert saved.meta.error
    assert saved.wav_path.exists()
