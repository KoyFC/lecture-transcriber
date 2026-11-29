"""HTTP client for whisper-server's /inference endpoint."""

from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import BinaryIO

import httpx

from lecture_transcriber_core.engine.errors import InferenceError


@dataclass(frozen=True, slots=True)
class Segment:
    start: float
    end: float
    text: str


@dataclass(frozen=True, slots=True)
class Transcript:
    text: str
    language: str
    segments: list[Segment]


@dataclass(frozen=True, slots=True)
class InferenceOptions:
    """How one piece of audio is transcribed.

    ``language`` is a code such as "en", or "auto". ``prompt`` is text the model continues from.
    ``vad`` skips the silences (the server needs a VAD model). ``beam_size`` and
    ``temperature_inc`` are only sent when set, otherwise the server's defaults apply.
    """

    language: str = "auto"
    prompt: str = ""
    vad: bool = False
    beam_size: int | None = None
    temperature_inc: float | None = None

    def form(self) -> dict[str, str]:
        fields = {
            "response_format": "verbose_json",
            "language": self.language,
            "no_language_probabilities": "true",  # skips a costly extra detection pass
            "token_timestamps": "false",  # otherwise the server cuts segments in mid-word
        }
        if self.prompt:
            fields["prompt"] = self.prompt
        if self.vad:
            fields["vad"] = "true"
        if self.beam_size is not None:
            fields["beam_size"] = str(self.beam_size)
        if self.temperature_inc is not None:
            fields["temperature_inc"] = str(self.temperature_inc)
        return fields


def request_transcript(
    base_url: str,
    audio: Path | bytes,
    options: InferenceOptions,
    timeout_s: float | None = None,
) -> Transcript:
    """Transcribe an audio file, or a WAV held in memory; ``timeout_s`` limits the wait."""
    if isinstance(audio, Path):
        with audio.open("rb") as handle:
            return _post(base_url, (audio.name, handle), options, timeout_s)
    return _post(base_url, ("audio.wav", audio), options, timeout_s)


def _post(
    base_url: str,
    file: tuple[str, bytes | BinaryIO],
    options: InferenceOptions,
    timeout_s: float | None,
) -> Transcript:
    response = httpx.post(
        f"{base_url}/inference",
        files={"file": file},
        data=options.form(),
        timeout=httpx.Timeout(timeout_s, connect=5.0),
    )
    if response.status_code != HTTPStatus.OK:
        raise InferenceError(f"HTTP {response.status_code}: {response.text}")
    body = response.json()
    return Transcript(
        text=body["text"].strip(),
        language=body["language"],
        segments=[Segment(s["start"], s["end"], s["text"].strip()) for s in body["segments"]],
    )
