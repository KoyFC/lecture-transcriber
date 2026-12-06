"""Streaming speech recognition for the live text: words appear as they are spoken."""

from pathlib import Path
from typing import Any

import numpy as np

from lecture_transcriber_core.audio import SAMPLE_RATE, Samples
from lecture_transcriber_core.engine.client import Segment

_THREADS = 2  # about 0.16 s of CPU per second of audio
_PAUSE_ENDS_PHRASE_S = 0.8
_FLUSH_SILENCE_S = 0.8  # the model needs this much audio after the last word to say it


class StreamingRecognizer:
    """Feeds audio block by block to a streaming recognizer and reports what it hears.

    ``folder`` holds the model files. ``language`` is a code the model knows ("es", "en", ...)
    or "auto", which lets it follow a speaker who switches language.

    ``push`` returns the text of the phrase being spoken, which may still change, and, when the
    speaker paused, the finished phrase as a segment; after that the text starts again from empty.
    """

    def __init__(self, folder: Path, language: str) -> None:
        import sherpa_onnx  # pyright: ignore[reportMissingTypeStubs]  # slow to load; used only here

        self._recognizer: Any = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(folder / "tokens.txt"),
            encoder=str(folder / "encoder.int8.onnx"),
            decoder=str(folder / "decoder.int8.onnx"),
            joiner=str(folder / "joiner.int8.onnx"),
            num_threads=_THREADS,
            sample_rate=SAMPLE_RATE,
            feature_dim=80,
            enable_endpoint_detection=True,
            rule2_min_trailing_silence=_PAUSE_ENDS_PHRASE_S,
            decoding_method="greedy_search",
        )
        self._language = language
        self._stream: Any = self._new_stream()
        self._samples = 0
        self._phrase_start = 0

    def push(self, block: Samples) -> tuple[str, Segment | None]:
        """Add a block of audio; return the text so far and the phrase it finished, if any."""
        self._stream.accept_waveform(SAMPLE_RATE, block.astype(np.float32) / 32768)
        self._samples += len(block)
        self._decode()
        text = self._text()
        if not self._recognizer.is_endpoint(self._stream):
            return text, None
        self._stream = self._new_stream()  # not reset(): that loses the next phrase's first word
        finished = self._segment(text)
        self._phrase_start = self._samples
        return "", finished

    def finish(self) -> Segment | None:
        """End the audio; return the phrase that was still being spoken, if any."""
        silence = np.zeros(int(_FLUSH_SILENCE_S * SAMPLE_RATE), dtype=np.float32)
        self._stream.accept_waveform(SAMPLE_RATE, silence)
        self._stream.input_finished()
        self._decode()
        return self._segment(self._text())

    def _new_stream(self) -> Any:
        stream = self._recognizer.create_stream()
        stream.set_option("language", self._language)
        return stream

    def _decode(self) -> None:
        while self._recognizer.is_ready(self._stream):
            self._recognizer.decode_stream(self._stream)

    def _text(self) -> str:
        return str(self._recognizer.get_result(self._stream)).strip()

    def _segment(self, text: str) -> Segment | None:
        if not text:
            return None
        return Segment(self._phrase_start / SAMPLE_RATE, self._samples / SAMPLE_RATE, text)
