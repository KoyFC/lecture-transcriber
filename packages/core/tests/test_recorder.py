import json
import sys
import wave
from collections.abc import Callable
from functools import partial
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from lecture_transcriber_core.audio import SAMPLE_RATE
from lecture_transcriber_core.audio.capture import FileSource
from lecture_transcriber_core.engine.client import Segment
from lecture_transcriber_core.engine.errors import EngineUnavailableError
from lecture_transcriber_core.engine.process import EngineProcess
from lecture_transcriber_core.recorder import (
    LIVE_MAX_S,
    MERGE_MAX_S,
    MIXED_MAX_S,
    LiveRecording,
    final_pass,
    level_db,
    merge_chunks,
    read_samples,
)
from lecture_transcriber_core.recordings import Recording, RecordingStore
from lecture_transcriber_core.transcription.chunker import Chunk
from lecture_transcriber_core.transcription.streaming import StreamingRecognizer

FAKE_SERVER = [sys.executable, str(Path(__file__).with_name("fake_whisper_server.py"))]
SECONDS = 65  # several live chunks, three of the final pass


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


def _record(
    tmp_path: Path,
    audio_file: Path,
    make_recognizer: Callable[[], StreamingRecognizer] | None = None,
) -> tuple[Recording, list[dict[str, Any]]]:
    events: list[dict[str, Any]] = []
    recording = RecordingStore(tmp_path / "recordings").create("Test", "mic")
    live = LiveRecording(
        FileSource(audio_file, speed=1000),
        recording,
        partial(EngineProcess, FAKE_SERVER, tmp_path / "model.bin"),
        "en",
        events.append,
        make_recognizer,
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
    assert entries[0][0] == 0.0
    assert entries[-1][1] == SECONDS
    assert all(a[1] == b[0] for a, b in pairwise(entries))
    assert all(end - start <= MERGE_MAX_S for start, end in entries)
    assert recording.meta.status == "transcribing"
    assert recording.meta.duration_s == SECONDS
    kinds = {event["event"] for event in events}
    assert {"level", "segment", "engine"} <= kinds
    texts = [e["text"] for e in events if e["event"] == "segment"]
    assert texts == ["Hello world."] * len(entries)


def test_the_first_live_text_does_not_wait_for_a_long_chunk(
    tmp_path: Path, audio_file: Path
) -> None:
    recording, _ = _record(tmp_path, audio_file)

    assert _entries(recording)[0][1] <= LIVE_MAX_S


PHRASE_BLOCKS = 30  # the fake recognizer ends a phrase every 3 s


class FakeRecognizer:
    """Hears one more word with every block and ends the phrase after ``PHRASE_BLOCKS``."""

    def __init__(self, fail_at_block: int | None = None) -> None:
        self._fail_at_block = fail_at_block
        self._blocks = 0
        self._phrase_blocks = 0

    def push(self, block: Any) -> tuple[str, Segment | None]:
        self._blocks += 1
        if self._blocks == self._fail_at_block:
            raise RuntimeError("model failed")
        self._phrase_blocks += 1
        if self._phrase_blocks < PHRASE_BLOCKS:
            return "word " * self._phrase_blocks, None
        return "", self._finished_phrase()

    def finish(self) -> Segment | None:
        return self._finished_phrase() if self._phrase_blocks else None

    def _finished_phrase(self) -> Segment:
        end = self._blocks / 10
        start = end - self._phrase_blocks / 10
        self._phrase_blocks = 0
        return Segment(start, end, "A phrase.")


def _fake_recognizer(**options: Any) -> Callable[[], StreamingRecognizer]:
    return lambda: FakeRecognizer(**options)  # type: ignore[return-value]


def test_a_streaming_recognizer_gives_the_live_text_and_keeps_the_audio(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_COUNT_FILE", str(tmp_path / "count"))
    recording, events = _record(tmp_path, audio_file, _fake_recognizer())

    with wave.open(str(audio_file)) as expected, wave.open(str(recording.wav_path)) as saved:
        assert saved.readframes(saved.getnframes()) == expected.readframes(expected.getnframes())
    kinds = [event["event"] for event in events]
    assert kinds.index("partial") < kinds.index("segment")
    partials = [e["text"] for e in events if e["event"] == "partial"]
    assert partials[0] == "word "
    assert "" in partials  # the text is cleared when a phrase ends
    segments = [e for e in events if e["event"] == "segment"]
    assert all(not e["final"] and e["text"] == "A phrase." for e in segments)
    assert len(segments) == SECONDS * 10 // PHRASE_BLOCKS + 1  # the last phrase ends with the audio
    assert [(s.start, s.end) for s in recording.live_segments()] == [
        (e["start"], e["end"]) for e in segments
    ]
    assert not (tmp_path / "count").exists()  # whisper-server was never asked


def test_a_recognizer_that_cannot_start_leaves_the_recording_going(
    tmp_path: Path, audio_file: Path
) -> None:
    def broken() -> StreamingRecognizer:
        raise OSError("model files are missing")

    recording, events = _record(tmp_path, audio_file, broken)

    assert recording.meta.duration_s == SECONDS
    assert recording.wav_path.stat().st_size == 44 + SECONDS * SAMPLE_RATE * 2
    assert any(e.get("state") == "unavailable" for e in events)
    assert not (recording.folder / "live.jsonl").exists()


def test_a_recognizer_that_fails_midway_stops_the_live_text_but_not_the_recording(
    tmp_path: Path, audio_file: Path
) -> None:
    recording, events = _record(tmp_path, audio_file, _fake_recognizer(fail_at_block=40))

    assert recording.wav_path.stat().st_size == 44 + SECONDS * SAMPLE_RATE * 2
    assert any(e.get("state") == "unavailable" for e in events)
    assert len([e for e in events if e["event"] == "segment"]) == 1


def test_merge_chunks_joins_consecutive_chunks_up_to_the_limit() -> None:
    eight = 8 * SAMPLE_RATE
    chunks = [Chunk(i * eight, (i + 1) * eight) for i in range(3)]

    assert merge_chunks(chunks, 20 * SAMPLE_RATE) == [
        Chunk(0, 2 * eight),
        Chunk(2 * eight, 3 * eight),
    ]
    assert merge_chunks(chunks[:1], 20 * SAMPLE_RATE) == chunks[:1]
    assert merge_chunks([], 20 * SAMPLE_RATE) == []


def test_an_engine_crash_loses_nothing(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_COUNT_FILE", str(tmp_path / "count"))
    monkeypatch.setenv("FAKE_CRASH_REQUESTS", "2")
    recording, events = _record(tmp_path, audio_file)

    entries = _entries(recording)
    assert (entries[0][0], entries[-1][1]) == (0.0, SECONDS)
    assert all(a[1] == b[0] for a, b in pairwise(entries))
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


def test_final_pass_cuts_shorter_chunks_in_a_mixed_language(
    tmp_path: Path, audio_file: Path
) -> None:
    def chunk_lengths(language: str) -> list[float]:
        (tmp_path / language).mkdir()
        recording, _ = _record(tmp_path / language, audio_file)
        events: list[dict[str, Any]] = []
        engine = partial(EngineProcess, FAKE_SERVER, tmp_path / "m.bin")
        final_pass(recording, engine, language, events.append)
        ends = [0.0, *(e["done"] for e in events if e["event"] == "progress")]
        return [end - start for start, end in pairwise(ends)]

    single, mixed = chunk_lengths("en"), chunk_lengths("es+en")

    assert max(single) > MIXED_MAX_S
    assert max(mixed) <= MIXED_MAX_S
    assert len(mixed) > len(single)


def test_final_pass_gives_the_vocabulary_to_the_engine(
    tmp_path: Path, audio_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recording, _ = _record(tmp_path, audio_file)
    log = tmp_path / "requests.jsonl"
    monkeypatch.setenv("FAKE_REQUEST_LOG", str(log))

    engine = partial(EngineProcess, FAKE_SERVER, tmp_path / "m.bin")
    final_pass(recording, engine, "en", print, vocabulary="overfitting")

    prompts = [json.loads(line).get("prompt", "") for line in log.read_text().splitlines()]
    assert prompts[0] == "overfitting"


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
