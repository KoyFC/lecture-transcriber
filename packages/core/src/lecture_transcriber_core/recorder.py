"""Recording from an audio source while transcribing it live.

Audio goes to disk first and the live transcription reads it back from there, so a slow or
failed engine never costs audio and memory does not grow with the length of the recording.
"""

import math
import queue
import threading
import wave
from collections import deque
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np

from lecture_transcriber_core.audio import BLOCK_SAMPLES, SAMPLE_RATE, Samples
from lecture_transcriber_core.audio.capture import AudioSource, MicSource
from lecture_transcriber_core.audio.media import compress_to_opus
from lecture_transcriber_core.audio.wav_writer import HEADER_SIZE, WavWriter
from lecture_transcriber_core.engine.client import InferenceOptions, Segment
from lecture_transcriber_core.engine.errors import EngineError
from lecture_transcriber_core.engine.process import EngineProcess
from lecture_transcriber_core.recordings import Recording
from lecture_transcriber_core.transcription.chunker import Chunk, Chunker
from lecture_transcriber_core.transcription.streaming import StreamingRecognizer
from lecture_transcriber_core.transcription.transcriber import ChunkTranscriber, EngineSupervisor

EventCallback = Callable[[dict[str, Any]], None]
"""Receives events such as {"event": "level", "db": -30.0}; may be called from any thread."""

_SILENCE_DB = -90.0
LIVE_MIN_S = 4.0  # the first live text appears after 4 to 8 s of speech
LIVE_MAX_S = 8.0
MERGE_MAX_S = 30.0  # a slow engine gets chunks joined up to this length, like the final pass
MIXED_MIN_S = 5.0  # in a mixed language the final pass cuts shorter, so that a change of
MIXED_MAX_S = 15.0  # language at a pause gets its own detection


def read_samples(wav_path: Path, chunk: Chunk) -> Samples:
    """Read the audio of ``chunk`` from a WAV written by ``WavWriter``."""
    return np.fromfile(
        wav_path,
        dtype=np.int16,
        count=chunk.end - chunk.start,
        offset=HEADER_SIZE + chunk.start * 2,
    )


def merge_chunks(chunks: list[Chunk], max_samples: int) -> list[Chunk]:
    """Join consecutive chunks while each result stays within ``max_samples``."""
    merged: list[Chunk] = []
    for chunk in chunks:
        if merged and chunk.end - merged[-1].start <= max_samples:
            merged[-1] = Chunk(merged[-1].start, chunk.end)
        else:
            merged.append(chunk)
    return merged


def level_db(block: Samples) -> float:
    """Return the loudness of ``block`` in dB relative to full scale (-90 for silence)."""
    rms = float(np.sqrt(np.mean(block.astype(np.float64) ** 2)))
    return max(_SILENCE_DB, 20 * math.log10(rms / 32768)) if rms > 0 else _SILENCE_DB


def open_microphone(recording: Recording, device: str | None) -> MicSource:
    """Open a microphone that notes in ``recording`` any stretch it could not capture."""
    return MicSource(device, lambda start_s, end_s: recording.meta.gaps.append((start_s, end_s)))


def _segment_event(recording: Recording, segment: Segment, final: bool) -> dict[str, Any]:
    return {
        "event": "segment",
        "id": recording.meta.id,
        "start": segment.start,
        "end": segment.end,
        "text": segment.text,
        "final": final,
    }


class LiveRecording:
    """Writes ``source`` to the recording's WAV and transcribes it as it is recorded.

    ``make_engine`` creates the engine process (see ``EngineSupervisor``). If the engine cannot
    be kept running, the live transcription stops and an "unavailable" engine event is sent,
    but the recording goes on; the final pass transcribes everything afterwards.

    With ``make_recognizer`` the live text comes from that streaming recognizer instead: it is
    sent as "partial" events while a phrase is spoken and as a "segment" when the phrase ends,
    and the engine is not used until the final pass.
    """

    def __init__(
        self,
        source: AudioSource,
        recording: Recording,
        make_engine: Callable[[], EngineProcess],
        language: str,
        on_event: EventCallback,
        make_recognizer: Callable[[], StreamingRecognizer] | None = None,
        vocabulary: str = "",
    ) -> None:
        self._source = source
        self._recording = recording
        self._on_event = on_event
        self._supervisor = EngineSupervisor(
            make_engine, lambda state: on_event({"event": "engine", "state": state})
        )
        options = InferenceOptions(language, vad=True)
        self._transcriber = ChunkTranscriber(self._supervisor, options, vocabulary)
        self._chunks: queue.Queue[Chunk | None] = queue.Queue()
        self._blocks: queue.Queue[Samples | None] = queue.Queue()  # for the streaming recognizer
        self._make_recognizer = make_recognizer
        self._abandon_backlog = threading.Event()
        self._samples = 0
        self._capture_thread = threading.Thread(target=self._capture, daemon=True)
        live = self._stream_live if make_recognizer else self._transcribe_live
        self._live_thread = threading.Thread(target=live, daemon=True)

    def start(self) -> None:
        self._capture_thread.start()
        self._live_thread.start()

    def wait(self, timeout_s: float | None = None) -> None:
        """Wait until the source ends by itself, or for ``timeout_s`` seconds."""
        self._capture_thread.join(timeout_s)

    def stop(self, drain: bool = False) -> None:
        """End the recording and leave it ready for the final pass.

        Chunks the live transcription has not reached yet are skipped, unless ``drain`` is set.
        """
        self._source.close()
        self._capture_thread.join()
        if not drain:
            self._abandon_backlog.set()
        self._chunks.put(None)
        self._blocks.put(None)
        self._live_thread.join()
        self._supervisor.close()
        meta = self._recording.meta
        meta.duration_s = self._samples / SAMPLE_RATE
        meta.status = "transcribing"
        self._recording.save_meta()

    def switch_microphone(self, device: str | None) -> None:
        """Move to another microphone while recording (a no-op for sources that are not one)."""
        if isinstance(self._source, MicSource):
            self._source.switch(device)

    def _capture(self) -> None:
        writer = WavWriter(self._recording.wav_path)
        chunker = Chunker(min_s=LIVE_MIN_S, max_s=LIVE_MAX_S)
        try:
            for block in self._source.blocks():
                writer.append(block)
                self._samples += len(block)
                self._on_event({"event": "level", "db": level_db(block)})
                if self._make_recognizer:
                    self._blocks.put(block)
                    continue
                for chunk in chunker.push(block):
                    self._chunks.put(chunk)
            if tail := chunker.finish():
                self._chunks.put(tail)
        except OSError as exc:
            self._on_event({"event": "error", "message": f"recording stopped: {exc}"})
        finally:
            writer.close()

    def _transcribe_live(self) -> None:
        engine_works = True
        backlog: deque[Chunk] = deque()
        finished = False
        while backlog or not finished:
            if not backlog:
                chunk = self._chunks.get()
                if chunk is None:
                    break
                backlog.append(chunk)
            while not finished:  # whatever piled up while the engine was busy goes in one call
                try:
                    chunk = self._chunks.get_nowait()
                except queue.Empty:
                    break
                if chunk is None:
                    finished = True
                else:
                    backlog.append(chunk)
            chunk, *rest = merge_chunks(list(backlog), int(MERGE_MAX_S * SAMPLE_RATE))
            backlog = deque(rest)
            if not engine_works or self._abandon_backlog.is_set():
                continue
            start_s, end_s = chunk.start / SAMPLE_RATE, chunk.end / SAMPLE_RATE
            try:
                audio = read_samples(self._recording.wav_path, chunk)
                segments = self._transcriber.transcribe(audio, start_s)
            except EngineError as exc:
                engine_works = False
                self._on_event({"event": "engine", "state": "unavailable", "detail": str(exc)})
                continue
            self._recording.append_live(start_s, end_s, segments)
            for segment in segments:
                self._on_event(_segment_event(self._recording, segment, final=False))

    def _stream_live(self) -> None:
        assert self._make_recognizer is not None
        recognizer: StreamingRecognizer | None = None
        try:
            self._on_event({"event": "engine", "state": "starting"})
            recognizer = self._make_recognizer()
            self._on_event({"event": "engine", "state": "ready"})
        except Exception as exc:  # the recording goes on without live text
            self._unavailable(exc)
        shown = ""
        while (block := self._blocks.get()) is not None:
            if recognizer is None or self._abandon_backlog.is_set():
                continue
            try:
                partial, segment = recognizer.push(block)
            except Exception as exc:
                recognizer = None
                self._unavailable(exc)
                continue
            if segment:
                self._commit(segment)
            if partial != shown:
                shown = partial
                self._on_event({"event": "partial", "id": self._recording.meta.id, "text": partial})
        if recognizer is None or self._abandon_backlog.is_set():
            return
        if segment := recognizer.finish():
            self._commit(segment)

    def _commit(self, segment: Segment) -> None:
        self._recording.append_live(segment.start, segment.end, [segment])
        self._on_event(_segment_event(self._recording, segment, final=False))

    def _unavailable(self, exc: Exception) -> None:
        self._on_event({"event": "engine", "state": "unavailable", "detail": str(exc)})


def _chunks_of(wav_path: Path, chunker: Chunker) -> Iterator[Chunk]:
    with wave.open(str(wav_path)) as wav:
        while block := wav.readframes(BLOCK_SAMPLES):
            yield from chunker.push(np.frombuffer(block, dtype=np.int16))
    if tail := chunker.finish():
        yield tail


def final_pass(
    recording: Recording,
    make_engine: Callable[[], EngineProcess],
    language: str,
    on_event: EventCallback,
    vocabulary: str = "",
) -> None:
    """Transcribe the whole recording again, more carefully than the live pass could.

    On success the transcript is saved, the recording is "done" and its audio is compressed to
    Opus (the WAV stays if that fails); if the engine cannot be
    kept running the recording is marked "failed" (its audio is untouched) and the error is raised.
    """
    supervisor = EngineSupervisor(
        make_engine, lambda state: on_event({"event": "engine", "state": state})
    )
    options = InferenceOptions(language, vad=True, beam_size=5, temperature_inc=0.2)
    transcriber = ChunkTranscriber(supervisor, options, vocabulary)
    chunker = Chunker(min_s=MIXED_MIN_S, max_s=MIXED_MAX_S) if "+" in language else Chunker()
    meta = recording.meta
    segments: list[Segment] = []
    try:
        for chunk in _chunks_of(recording.wav_path, chunker):
            audio = read_samples(recording.wav_path, chunk)
            for segment in transcriber.transcribe(audio, chunk.start / SAMPLE_RATE):
                segments.append(segment)
                on_event(_segment_event(recording, segment, final=True))
            progress = {"event": "progress", "id": meta.id, "stage": "final"}
            on_event({**progress, "done": chunk.end / SAMPLE_RATE, "total": meta.duration_s})
    except EngineError as exc:
        meta.status, meta.error = "failed", str(exc)
        recording.save_meta()
        raise
    finally:
        supervisor.close()
    recording.write_transcript(segments)
    meta.status, meta.error = "done", None
    recording.save_meta()
    compress_to_opus(recording.wav_path, recording.opus_path)
