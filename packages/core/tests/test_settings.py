from pathlib import Path

import pytest

from lecture_transcriber_core.paths import DATA_DIR_ENV
from lecture_transcriber_core.settings import MAX_VOCABULARY_CHARS, Settings, merge_vocabulary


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
    assert settings.scroll_speed == "normal"
    assert settings.vocabulary == ""


def test_settings_survive_a_restart() -> None:
    settings = Settings()
    settings.update(
        {
            "language": "es",
            "model": "small",
            "device": "gpu",
            "appearance": "dark",
            "queue_order": "newest_first",
            "scroll_speed": "fast",
            "vocabulary": "overfitting, dataset",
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


def test_a_bad_scroll_speed_is_refused() -> None:
    settings = Settings()
    with pytest.raises(ValueError, match="scroll_speed must be one of slow, normal"):
        settings.update({"scroll_speed": "warp"})
    assert settings == Settings()


def test_a_bad_queue_order_is_refused() -> None:
    settings = Settings()
    with pytest.raises(ValueError, match="queue_order must be one of oldest_first, newest_first"):
        settings.update({"queue_order": "random"})
    assert settings == Settings()


def test_the_vocabulary_has_a_limit_because_it_shares_the_prompt() -> None:
    settings = Settings()
    settings.update({"vocabulary": "x" * MAX_VOCABULARY_CHARS})
    with pytest.raises(ValueError, match="vocabulary must have at most 300 characters"):
        settings.update({"vocabulary": "x" * (MAX_VOCABULARY_CHARS + 1)})
    assert len(settings.vocabulary) == MAX_VOCABULARY_CHARS


def test_merged_vocabularies_have_no_repeats_and_fit_the_limit() -> None:
    assert (
        merge_vocabulary("overfitting, Dataset", "dataset, GPU,  ") == "overfitting, Dataset, GPU"
    )
    long = ", ".join(f"term{n}" for n in range(100))
    merged = merge_vocabulary("first", long)
    assert merged.startswith("first, term0")
    assert len(merged) <= MAX_VOCABULARY_CHARS


def test_summaries_are_off_until_a_provider_is_chosen() -> None:
    settings = Settings.load()
    assert settings.summary_provider == "none"
    assert (settings.summary_model, settings.summary_base_url, settings.summary_consent) == (
        "",
        "",
        [],
    )


def test_summary_settings_survive_a_restart() -> None:
    settings = Settings()
    settings.update(
        {
            "summary_provider": "openai_compatible",
            "summary_model": "llama3",
            "summary_base_url": "http://localhost:11434/v1",
            "summary_consent": ["openai_compatible"],
        }
    )
    settings.save()
    assert Settings.load() == settings


@pytest.mark.parametrize(
    "change",
    [
        {"summary_provider": "bing"},
        {"summary_base_url": "localhost:11434"},
        {"summary_consent": ["bing"]},
        {"summary_consent": "anthropic"},
    ],
)
def test_bad_summary_settings_are_refused(change: dict[str, object]) -> None:
    settings = Settings()
    with pytest.raises(ValueError, match="summary_"):
        settings.update(change)
    assert settings == Settings()
