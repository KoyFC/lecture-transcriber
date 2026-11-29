"""Recognising what Whisper writes when there is no speech, and building the prompt from the rest.

The engine's own confidence fields (``no_speech_prob``, ``avg_logprob``) do not separate
hallucinations from speech (see docs/measurements.md), so this looks at the text itself.
"""

import re
import zlib
from collections.abc import Iterable, Sequence

_NON_SPEECH_TAGS = re.compile(r"(?:\s*(?:\[[^\]]*\]|\([^)]*\)|♪+))+\s*", re.IGNORECASE)
_NOT_WORD = re.compile(r"[^\w\s]")

_MIN_CHARS_FOR_RATIO = 30  # shorter texts compress badly whatever they say
_MAX_COMPRESSION_RATIO = 2.4  # the threshold Whisper itself uses for repetitive output
_MIN_WORDS_TO_CALL_A_REPEAT = 3  # "Okay." twice in a row is speech, a whole sentence is a loop
_RECENT_TO_COMPARE = 3

_PHRASES = {
    "en": (
        "thank you for watching",
        "thanks for watching",
        "please subscribe",
        "subtitles by",
        "end of the video",
    ),
    "es": (
        "gracias por ver",
        "suscríbete",
        "subtítulos realizados por",
        "subtítulos por",
        "fin del vídeo",
    ),
}
_ANY_LANGUAGE = ("amara org",)  # phrases are matched after punctuation is removed


def _normalised(text: str) -> str:
    return " ".join(_NOT_WORD.sub(" ", text.lower()).split())


def compression_ratio(text: str) -> float:
    """Return how many times smaller ``text`` gets when compressed; loops compress a lot."""
    data = text.encode()
    return len(data) / len(zlib.compress(data))


def is_hallucination(text: str, recent: Sequence[str], language: str) -> bool:
    """Return True if ``text`` looks like something Whisper made up.

    ``recent`` holds the segments kept just before this one, oldest first.
    """
    normalised = _normalised(text)
    if not normalised or _NON_SPEECH_TAGS.fullmatch(text):
        return True
    if any(phrase in normalised for phrase in (*_PHRASES.get(language, ()), *_ANY_LANGUAGE)):
        return True
    if len(text) >= _MIN_CHARS_FOR_RATIO and compression_ratio(text) > _MAX_COMPRESSION_RATIO:
        return True
    repeats = normalised in {_normalised(r) for r in recent[-_RECENT_TO_COMPARE:]}
    return repeats and len(normalised.split()) >= _MIN_WORDS_TO_CALL_A_REPEAT


def prompt_tail(texts: Iterable[str], max_chars: int = 600) -> str:
    """Return the end of ``texts`` joined, at most ``max_chars`` long and starting at a word."""
    joined = " ".join(texts)
    if len(joined) <= max_chars:
        return joined
    tail = joined[-max_chars:]
    return tail.partition(" ")[2] or tail
