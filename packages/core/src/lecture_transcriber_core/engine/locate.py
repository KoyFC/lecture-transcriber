"""Finding the whisper-server binary."""

import os
import sys
from pathlib import Path

from lecture_transcriber_core.engine.errors import EngineNotFoundError
from lecture_transcriber_core.paths import engines_dir

OVERRIDE_ENV = "LECTURE_TRANSCRIBER_WHISPER_SERVER"
EXECUTABLE = "whisper-server.exe" if sys.platform == "win32" else "whisper-server"


def find_whisper_server(variant: str) -> Path:
    """Return the binary named by the override variable, else the installed ``variant`` build."""
    override = os.environ.get(OVERRIDE_ENV)
    path = Path(override) if override else engines_dir() / variant / EXECUTABLE
    if not path.is_file():
        raise EngineNotFoundError(
            f"whisper-server not found at {path}; install a build there "
            f"or set {OVERRIDE_ENV} to its path"
        )
    return path
