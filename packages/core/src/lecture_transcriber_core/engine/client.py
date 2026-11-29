"""HTTP client for whisper-server's /inference endpoint."""

from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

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


def request_transcript(base_url: str, audio: Path, language: str) -> Transcript:
    """Transcribe ``audio`` (``language`` is a code such as "en", or "auto")."""
    with audio.open("rb") as handle:
        response = httpx.post(
            f"{base_url}/inference",
            files={"file": (audio.name, handle)},
            data={
                "response_format": "verbose_json",
                "language": language,
                "no_language_probabilities": "true",  # skips a costly extra detection pass
            },
            timeout=httpx.Timeout(None, connect=5.0),  # long audio can take minutes
        )
    if response.status_code != HTTPStatus.OK:
        raise InferenceError(f"HTTP {response.status_code}: {response.text}")
    body = response.json()
    return Transcript(
        text=body["text"].strip(),
        language=body["language"],
        segments=[Segment(s["start"], s["end"], s["text"].strip()) for s in body["segments"]],
    )
