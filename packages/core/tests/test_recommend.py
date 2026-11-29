import pytest

from lecture_transcriber_core.models import load_catalog
from lecture_transcriber_core.recommend import QUALITIES, recommend_model


def test_each_quality_gets_a_larger_model() -> None:
    assert [recommend_model("es", quality) for quality in QUALITIES] == [
        "tiny",
        "small",
        "large-v3-turbo",
    ]


def test_english_uses_the_english_only_tiny_model() -> None:
    assert recommend_model("en", "fast") == "tiny.en"
    assert recommend_model("en", "balanced") == "small"


def test_an_unknown_quality_is_refused() -> None:
    with pytest.raises(ValueError, match="quality"):
        recommend_model("es", "best")


@pytest.mark.parametrize("quality", QUALITIES)
@pytest.mark.parametrize("language", ["auto", "en", "es"])
def test_every_recommendation_is_in_the_catalog(language: str, quality: str) -> None:
    assert recommend_model(language, quality) in load_catalog()
