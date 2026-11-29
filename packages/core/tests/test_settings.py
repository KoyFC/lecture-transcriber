from pathlib import Path

import pytest

from lecture_transcriber_core.paths import DATA_DIR_ENV
from lecture_transcriber_core.settings import Settings


@pytest.fixture(autouse=True)
def data_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))


def test_defaults_when_nothing_was_saved() -> None:
    settings = Settings.load()
    assert (settings.microphone, settings.language, settings.model, settings.device) == (
        None,
        "auto",
        None,
        "auto",
    )


def test_settings_survive_a_restart() -> None:
    settings = Settings()
    settings.update({"language": "es", "model": "small", "device": "gpu"})
    settings.save()
    assert Settings.load() == settings


def test_unknown_settings_and_bad_devices_are_refused() -> None:
    settings = Settings()
    with pytest.raises(ValueError, match="unknown settings: colour"):
        settings.update({"colour": "red"})
    with pytest.raises(ValueError, match="device must be"):
        settings.update({"device": "tpu"})
    assert settings == Settings()
