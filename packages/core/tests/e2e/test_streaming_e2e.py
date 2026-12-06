"""End to end: the real streaming recognizer and its model (downloaded the first time, ~680 MB).

Run with ``uv run pytest -m e2e packages/core/tests/e2e/test_streaming_e2e.py``.
"""

import re
import wave
from pathlib import Path

import numpy as np
import pytest

from lecture_transcriber_core.audio import BLOCK_SAMPLES
from lecture_transcriber_core.models import ModelStore
from lecture_transcriber_core.transcription.streaming import StreamingRecognizer

JFK = Path(__file__).parents[1] / "data" / "jfk.wav"
MODEL = "nemotron-3.5-streaming"

pytestmark = pytest.mark.e2e


@pytest.fixture(scope="module")
def model_folder() -> Path:
    store = ModelStore.default()
    return store.ensure_installed(MODEL).parent


def _hear(folder: Path, language: str) -> tuple[list[str], list[str]]:
    with wave.open(str(JFK)) as wav:
        audio = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
    recognizer = StreamingRecognizer(folder, language)
    partials: list[str] = []
    phrases: list[str] = []
    for start in range(0, len(audio), BLOCK_SAMPLES):
        text, segment = recognizer.push(audio[start : start + BLOCK_SAMPLES])
        partials.append(text)
        if segment:
            phrases.append(segment.text)
    if segment := recognizer.finish():
        phrases.append(segment.text)
    return partials, phrases


@pytest.mark.parametrize("language", ["en", "auto"])
def test_hears_the_jfk_sample_word_by_word(model_folder: Path, language: str) -> None:
    partials, phrases = _hear(model_folder, language)

    assert any(partials)  # text showed up before the phrases ended
    words = re.sub(r"[^a-z ]", "", " ".join(phrases).lower())
    # the first word of a phrase may be misheard, not lost
    assert "not what your country can do for you" in words
    assert "what you can do for your country" in words
