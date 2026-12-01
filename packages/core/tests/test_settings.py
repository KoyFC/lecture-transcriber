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
    assert settings.appearance == "system"
    assert settings.live_model is None
    assert settings.queue_order == "oldest_first"


def test_settings_survive_a_restart() -> None:
    settings = Settings()
    settings.update(
        {
            "language": "es",
            "model": "small",
            "device": "gpu",
            "appearance": "dark",
            "queue_order": "newest_first",
        }
    )
    settings.save()
    assert Settings.load() == settings


def test_unknown_settings_and_bad_devices_are_refused() -> None:
    settings = Settings()
    with pytest.raises(ValueError, match="unknown settings: color"):
        settings.update({"color": "red"})
    with pytest.raises(ValueError, match="device must be"):
        settings.update({"device": "tpu"})
    assert settings == Settings()


def test_a_bad_appearance_is_refused() -> None:
    settings = Settings()
    with pytest.raises(ValueError, match="appearance must be one of system, light, dark"):
        settings.update({"appearance": "blue"})
    assert settings == Settings()


def test_a_bad_queue_order_is_refused() -> None:
    settings = Settings()
    with pytest.raises(ValueError, match="queue_order must be one of oldest_first, newest_first"):
        settings.update({"queue_order": "random"})
    assert settings == Settings()
