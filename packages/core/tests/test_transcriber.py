import hashlib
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


def _requests(log: Path) -> list[dict[str, str]]:
    return [json.loads(line) for line in log.read_text().splitlines()]


MIXED = InferenceOptions("es+en", vad=True)


def _transcribe_once(supervisor: EngineSupervisor, options: InferenceOptions) -> None:
    try:
        ChunkTranscriber(supervisor, options).transcribe(CHUNK, 0.0)
    finally:
        supervisor.close()


def test_a_mixed_language_asks_the_engine_to_detect_it_and_rate_each_language(
    supervisor: EngineSupervisor, requests_log: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_LANGUAGE_PROBABILITIES", '{"en": 0.9, "es": 0.1}')
    _transcribe_once(supervisor, MIXED)

    (request,) = _requests(requests_log)
    assert (request["language"], request["no_language_probabilities"]) == ("auto", "false")


def test_a_single_language_is_sent_as_it_is(
    supervisor: EngineSupervisor, requests_log: Path
) -> None:
    _transcribe_once(supervisor, OPTIONS)

    (request,) = _requests(requests_log)
    assert (request["language"], request["no_language_probabilities"]) == ("en", "true")


def test_a_phrase_in_either_language_of_a_mixed_setting_is_kept_as_heard(
    supervisor: EngineSupervisor, requests_log: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_LANGUAGE_PROBABILITIES", '{"en": 0.2, "es": 0.7, "gl": 0.1}')
    _transcribe_once(supervisor, MIXED)

    assert len(_requests(requests_log)) == 1


def test_another_language_heard_in_a_mixed_setting_is_asked_again_in_the_likelier_one(
    supervisor: EngineSupervisor, requests_log: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_LANGUAGE_PROBABILITIES", '{"gl": 0.6, "en": 0.3, "es": 0.1}')
    _transcribe_once(supervisor, MIXED)

    assert [r["language"] for r in _requests(requests_log)] == ["auto", "en"]


def test_a_mixed_setting_without_probabilities_keeps_what_the_engine_said(
    supervisor: EngineSupervisor, requests_log: Path
) -> None:
    _transcribe_once(supervisor, MIXED)

    assert len(_requests(requests_log)) == 1


def test_the_vocabulary_starts_the_prompt_and_the_text_so_far_follows(
    supervisor: EngineSupervisor, requests_log: Path
) -> None:
    transcriber = ChunkTranscriber(supervisor, OPTIONS, vocabulary="overfitting, dataset")
    try:
        transcriber.transcribe(CHUNK, 0.0)
        transcriber.transcribe(CHUNK, 30.0)
    finally:
        supervisor.close()
    assert _prompts(requests_log) == ["overfitting, dataset", "overfitting, dataset Hello world."]


def test_the_vocabulary_leaves_room_for_the_text_so_far_within_the_prompt_limit(
    supervisor: EngineSupervisor, requests_log: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = " ".join(hashlib.sha256(str(i).encode()).hexdigest()[:6] for i in range(120))
    monkeypatch.setenv("FAKE_TEXT", text)  # varied, so that it is not taken for a loop
    vocabulary = " ".join(f"t{i:03d}" for i in range(50))  # 299 characters, the most allowed
    transcriber = ChunkTranscriber(supervisor, OPTIONS, vocabulary=vocabulary)
    try:
        transcriber.transcribe(CHUNK, 0.0)
        transcriber.transcribe(CHUNK, 30.0)
    finally:
        supervisor.close()
    prompt = _prompts(requests_log)[1]
    assert prompt.startswith(vocabulary + " ")
    assert prompt.endswith(text[-30:])  # the end of the text so far, cut to what fits
    assert len(prompt) <= 600
