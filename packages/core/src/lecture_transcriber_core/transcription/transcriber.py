"""Transcribing chunks of audio with an engine that is restarted when it fails."""

import time
from collections import deque
from collections.abc import Callable
from dataclasses import replace

import numpy as np

from lecture_transcriber_core.audio import SAMPLE_RATE, Samples
from lecture_transcriber_core.audio.wav_writer import wav_bytes
from lecture_transcriber_core.engine.client import InferenceOptions, Segment, Transcript
from lecture_transcriber_core.engine.errors import (
    EngineCrashedError,
    EngineHungError,
    EngineStartError,
    EngineUnavailableError,
)
from lecture_transcriber_core.engine.process import EngineProcess
from lecture_transcriber_core.transcription.filters import is_hallucination, prompt_tail

_MAX_RESTARTS = 3
_RESTART_WINDOW_S = 600.0
_MIN_TIMEOUT_S = 120.0
_TIMEOUT_PER_AUDIO_SECOND = 10.0
_MIN_SAMPLES = int(1.1 * SAMPLE_RATE)  # the engine ignores audio shorter than one second
_RECENT_SEGMENTS = 40

_FAILURES = (EngineCrashedError, EngineHungError, EngineStartError)


class EngineSupervisor:
    """Owns the engine process: starts it on first use and replaces it when it fails.

    A chunk that hit a crash or a hang is sent again to the new process. After more than
    ``_MAX_RESTARTS`` failures within ``_RESTART_WINDOW_S`` it gives up with
    ``EngineUnavailableError`` so the caller can carry on without transcription.
    ``on_state`` is told "starting", "ready" and "restarted".
    """

    def __init__(
        self,
        make_engine: Callable[[], EngineProcess],
        on_state: Callable[[str], None] = lambda state: None,
    ) -> None:
        self._make_engine = make_engine
        self._on_state = on_state
        self._engine: EngineProcess | None = None
        self._failures: deque[float] = deque()

    def transcribe(
        self, audio: bytes, options: InferenceOptions, timeout_s: float | None = None
    ) -> Transcript:
        while True:
            try:
                return self._running_engine().transcribe(audio, options, timeout_s)
            except _FAILURES as exc:
                self._record_failure(exc)
                self.close()
                self._on_state("restarted")

    def close(self) -> None:
        if self._engine is not None:
            self._engine.stop()
            self._engine = None

    def _running_engine(self) -> EngineProcess:
        if self._engine is None:
            self._on_state("starting")
            engine = self._make_engine()
            engine.start()  # a failed start is handled like any other failure
            self._engine = engine
            self._on_state("ready")
        return self._engine

    def _record_failure(self, cause: Exception) -> None:
        now = time.monotonic()
        while self._failures and now - self._failures[0] > _RESTART_WINDOW_S:
            self._failures.popleft()
        self._failures.append(now)
        if len(self._failures) > _MAX_RESTARTS:
            self.close()
            raise EngineUnavailableError(
                f"whisper-server failed {len(self._failures)} times in a row: {cause}"
            ) from cause


class ChunkTranscriber:
    """Transcribes consecutive chunks of one recording, handing the text so far on as context.

    ``options`` carries the language, VAD and decoding settings; the prompt is added here.
    Only segments that pass the hallucination filter reach the result and the prompt.
    """

    def __init__(self, supervisor: EngineSupervisor, options: InferenceOptions) -> None:
        self._supervisor = supervisor
        self._options = options
        self._recent: deque[str] = deque(maxlen=_RECENT_SEGMENTS)

    def transcribe(self, audio: Samples, offset_s: float) -> list[Segment]:
        """Transcribe a chunk that starts ``offset_s`` seconds into the recording."""
        padded = np.pad(audio, (0, max(0, _MIN_SAMPLES - len(audio))))
        options = replace(self._options, prompt=prompt_tail(self._recent))
        timeout_s = max(_MIN_TIMEOUT_S, _TIMEOUT_PER_AUDIO_SECOND * len(padded) / SAMPLE_RATE)
        transcript = self._supervisor.transcribe(wav_bytes(padded), options, timeout_s)
        kept: list[Segment] = []
        for segment in transcript.segments:
            if is_hallucination(segment.text, list(self._recent), transcript.language):
                continue
            self._recent.append(segment.text)
            kept.append(Segment(segment.start + offset_s, segment.end + offset_s, segment.text))
        return kept
