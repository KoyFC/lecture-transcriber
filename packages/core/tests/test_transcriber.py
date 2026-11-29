import json
import sys
from pathlib import Path

import numpy as np
import pytest

from lecture_transcriber_core.audio import SAMPLE_RATE
from lecture_transcriber_core.audio.wav_writer import HEADER_SIZE
from lecture_transcriber_core.engine.client import InferenceOptions, Transcript
from lecture_transcriber_core.engine.errors import EngineUnavailableError
from lecture_transcriber_core.engine.process import EngineProcess
from lecture_transcriber_core.transcription.transcriber import ChunkTranscriber, EngineSupervisor

FAKE_SERVER = [sys.executable, str(Path(__file__).with_name("fake_whisper_server.py"))]
OPTIONS = InferenceOptions("en", vad=True)
CHUNK = np.zeros(2 * SAMPLE_RATE, dtype=np.int16)


@pytest.fixture
def supervisor(tmp_path: Path) -> EngineSupervisor:
    return EngineSupervisor(lambda: EngineProcess(FAKE_SERVER, tmp_path / "model.bin"))


@pytest.fixture
def requests_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    log = tmp_path / "requests.jsonl"
    monkeypatch.setenv("FAKE_REQUEST_LOG", str(log))
    return log


def _prompts(log: Path) -> list[str]:
    return [json.loads(line).get("prompt", "") for line in log.read_text().splitlines()]


def _count_requests(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **env: str) -> None:
    monkeypatch.setenv("FAKE_COUNT_FILE", str(tmp_path / "count"))
    for name, value in env.items():
        monkeypatch.setenv(name, value)


def test_a_crash_midway_is_recovered_and_the_chunk_is_sent_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _count_requests(tmp_path, monkeypatch, FAKE_CRASH_REQUESTS="2")
    states: list[str] = []
    supervisor = EngineSupervisor(
        lambda: EngineProcess(FAKE_SERVER, tmp_path / "m.bin"), states.append
    )
    try:
        texts = [supervisor.transcribe(b"wav", OPTIONS).text for _ in range(3)]
    finally:
        supervisor.close()
    assert texts == ["Hello world."] * 3
    assert states == ["starting", "ready", "restarted", "starting", "ready"]


def test_a_hung_engine_is_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, supervisor: EngineSupervisor
) -> None:
    _count_requests(tmp_path, monkeypatch, FAKE_HANG_REQUESTS="2")
    try:
        assert supervisor.transcribe(b"wav", OPTIONS, timeout_s=5).text == "Hello world."
        assert supervisor.transcribe(b"wav", OPTIONS, timeout_s=1).text == "Hello world."
    finally:
        supervisor.close()


def test_it_gives_up_when_the_engine_keeps_failing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, supervisor: EngineSupervisor
) -> None:
    _count_requests(tmp_path, monkeypatch, FAKE_CRASH_REQUESTS="1,2,3,4")
    with pytest.raises(EngineUnavailableError, match="4 times"):
        supervisor.transcribe(b"wav", OPTIONS)


def test_segment_times_are_moved_to_the_position_of_the_chunk(
    supervisor: EngineSupervisor,
) -> None:
    try:
        segments = ChunkTranscriber(supervisor, OPTIONS).transcribe(CHUNK, offset_s=60.0)
    finally:
        supervisor.close()
    assert [(s.start, s.end, s.text) for s in segments] == [(60.0, 62.0, "Hello world.")]


def test_text_so_far_is_the_prompt_of_the_next_chunk(
    supervisor: EngineSupervisor, requests_log: Path
) -> None:
    transcriber = ChunkTranscriber(supervisor, OPTIONS)
    try:
        transcriber.transcribe(CHUNK, 0.0)
        transcriber.transcribe(CHUNK, 30.0)
    finally:
        supervisor.close()
    assert _prompts(requests_log) == ["", "Hello world."]


def test_hallucinations_are_dropped_and_never_reach_the_prompt(
    supervisor: EngineSupervisor, requests_log: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_TEXT", "[BLANK_AUDIO]")
    transcriber = ChunkTranscriber(supervisor, OPTIONS)
    try:
        assert transcriber.transcribe(CHUNK, 0.0) == []
        transcriber.transcribe(CHUNK, 30.0)
    finally:
        supervisor.close()
    assert _prompts(requests_log) == ["", ""]


class _RecordingSupervisor(EngineSupervisor):
    """Remembers the audio it is given instead of running an engine."""

    def __init__(self) -> None:
        super().__init__(lambda: pytest.fail("no engine should start"))
        self.sent: list[bytes] = []

    def transcribe(
        self, audio: bytes, options: InferenceOptions, timeout_s: float | None = None
    ) -> Transcript:
        self.sent.append(audio)
        return Transcript("", "en", [])


def test_audio_shorter_than_a_second_is_padded() -> None:
    supervisor = _RecordingSupervisor()
    ChunkTranscriber(supervisor, OPTIONS).transcribe(np.ones(SAMPLE_RATE // 2, dtype=np.int16), 0.0)
    assert len(supervisor.sent[0]) == HEADER_SIZE + int(1.1 * SAMPLE_RATE) * 2
