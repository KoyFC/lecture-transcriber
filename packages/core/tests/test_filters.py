import pytest

from lecture_transcriber_core.transcription.filters import (
    compression_ratio,
    is_hallucination,
    prompt_tail,
)

# Output the real engine produced for silence and noise in the phase 1 spike.
SPIKE_HALLUCINATIONS = [
    "[BLANK_AUDIO]",
    "[BREAKING]",
    "[END] [END] [END]",
    "[no audio]",
    "(silence)",
    "♪♪",
    "That was the end of the video. Thank you for watching.",
]


@pytest.mark.parametrize("text", SPIKE_HALLUCINATIONS)
def test_silence_hallucinations_are_recognised(text: str) -> None:
    assert is_hallucination(text, [], "en")


@pytest.mark.parametrize(
    "text",
    [
        "right through the earth. How funny it'll seem to come out",
        "Yes.",
        "Thank you very much for your question.",
        "The array [1, 2, 3] has three elements.",
    ],
)
def test_speech_is_kept(text: str) -> None:
    assert not is_hallucination(text, [], "en")


def test_phrases_depend_on_the_language() -> None:
    assert is_hallucination("Gracias por ver el vídeo.", [], "es")
    assert not is_hallucination("Gracias por ver el vídeo.", [], "en")
    assert is_hallucination("Subtitles by the Amara.org community", [], "fr")


def test_a_long_sentence_repeated_is_a_loop() -> None:
    sentence = "We will see this again in the next lecture."
    assert is_hallucination(sentence, ["Hello.", sentence], "en")
    assert is_hallucination("we will see this again in the next lecture", [sentence], "en")


def test_short_repeats_and_old_repeats_are_speech() -> None:
    assert not is_hallucination("Okay.", ["Okay."], "en")
    sentence = "We will see this again in the next lecture."
    assert not is_hallucination(sentence, [sentence, "a b", "c d", "e f"], "en")


def test_repetitive_text_compresses_a_lot() -> None:
    assert is_hallucination("the the the the the the the the the the the the", [], "en")
    assert compression_ratio("a quick brown fox jumps over the lazy dog") < 1.5


def test_prompt_tail_keeps_the_end_starting_at_a_word() -> None:
    assert prompt_tail(["one two", "three"], 100) == "one two three"
    assert prompt_tail(["alpha beta gamma delta"], 14) == "gamma delta"
    assert len(prompt_tail(["word " * 500], 600)) <= 600
