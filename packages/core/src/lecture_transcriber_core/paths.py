"""Locations of user data."""

import os
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "lecture-transcriber"
DATA_DIR_ENV = "LECTURE_TRANSCRIBER_DATA_DIR"


def data_dir() -> Path:
    """Return the user data directory (override with LECTURE_TRANSCRIBER_DATA_DIR)."""
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        return Path(override)
    return Path(user_data_dir(APP_NAME, appauthor=False))


def models_dir() -> Path:
    """Return the directory that holds downloaded models."""
    return data_dir() / "models"


def engines_dir() -> Path:
    """Return the directory that holds whisper-server builds, one folder per variant."""
    return data_dir() / "engines"


def recordings_dir() -> Path:
    """Return the directory that holds one folder per recording."""
    return data_dir() / "recordings"


def subjects_path() -> Path:
    """Return the file that holds the subjects."""
    return data_dir() / "subjects.json"


def index_path() -> Path:
    """Return the recordings index, a cache that can be deleted."""
    return data_dir() / "index.sqlite3"
