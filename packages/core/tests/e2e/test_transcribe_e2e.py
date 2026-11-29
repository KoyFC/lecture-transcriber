"""End to end: the real whisper-server and a real model.

Run with ``LECTURE_TRANSCRIBER_WHISPER_SERVER=/path/to/whisper-server uv run pytest -m e2e``.
The tiny.en model is downloaded to the user data folder the first time.
"""

import os
import re
from pathlib import Path

import pytest

from lecture_transcriber_core.cli import main
from lecture_transcriber_core.engine.locate import OVERRIDE_ENV

JFK = Path(__file__).parents[1] / "data" / "jfk.wav"

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(OVERRIDE_ENV not in os.environ, reason=f"{OVERRIDE_ENV} is not set"),
]


def test_transcribes_the_jfk_sample(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["transcribe", str(JFK), "--model", "tiny.en", "--language", "en"])

    assert exit_code == 0
    words = re.sub(r"[^a-z ]", "", capsys.readouterr().out.lower())
    assert "ask not what your country can do for you" in words
