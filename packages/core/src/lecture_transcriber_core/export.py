"""Writing a transcript as plain text, Markdown or SRT subtitles."""

import math
import textwrap
from collections.abc import Sequence

from lecture_transcriber_core.engine.client import Segment
from lecture_transcriber_core.recordings import Recording, RecordingMeta

FORMATS = ("txt", "md", "srt")

_PARAGRAPH_PAUSE_S = 2.0
_PARAGRAPH_MAX_CHARS = 600  # after this, the next end of a sentence starts a new paragraph
_TIMESTAMP_EVERY_S = 300.0
_SUBTITLE_MAX_S = 7.0
_SUBTITLE_LINE_CHARS = 42
_SUBTITLE_MAX_CHARS = 70  # two lines, with room for words that do not fit exactly


def _paragraphs(segments: Sequence[Segment]) -> list[tuple[float, str]]:
    """Group segments into (start, text) paragraphs.

    A paragraph ends at a long pause, or at the end of a sentence once it is long enough.
    """
    paragraphs: list[tuple[float, str]] = []
    previous_end = 0.0
    for segment in segments:
        text = paragraphs[-1][1] if paragraphs else ""
        too_long = len(text) >= _PARAGRAPH_MAX_CHARS and text.endswith((".", "?", "!"))
        if paragraphs and segment.start - previous_end <= _PARAGRAPH_PAUSE_S and not too_long:
            start, text = paragraphs[-1]
            paragraphs[-1] = (start, f"{text} {segment.text}")
        else:
            paragraphs.append((segment.start, segment.text))
        previous_end = segment.end
    return paragraphs


def _clock(seconds: float, millisecond_separator: str | None = None) -> str:
    total_ms = round(seconds * 1000)
    hours, rest = divmod(total_ms, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    clock = f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return clock if millisecond_separator is None else f"{clock}{millisecond_separator}{millis:03d}"


def to_text(segments: Sequence[Segment]) -> str:
    return "".join(f"{text}\n\n" for _, text in _paragraphs(segments))


def to_markdown(meta: RecordingMeta, segments: Sequence[Segment]) -> str:
    lines = [f"# {meta.title}", "", f"*{meta.created[:10]}*", ""]
    last_marked = -_TIMESTAMP_EVERY_S
    for start, text in _paragraphs(segments):
        if start - last_marked >= _TIMESTAMP_EVERY_S:
            lines += [f"**[{_clock(start)}]**", ""]
            last_marked = start
        lines += [text, ""]
    return "\n".join(lines)


def _subtitles(segment: Segment) -> list[Segment]:
    """Split a segment into pieces short enough to read on screen, timed by their length."""
    count = max(
        math.ceil((segment.end - segment.start) / _SUBTITLE_MAX_S),
        math.ceil(len(segment.text) / _SUBTITLE_MAX_CHARS),
    )
    words = segment.text.split()
    target = len(segment.text) / count
    pieces: list[list[str]] = [[]]
    size = 0
    for word in words:
        if size >= target * len(pieces) and len(pieces) < count:
            pieces.append([])
        pieces[-1].append(word)
        size += len(word) + 1
    texts = [" ".join(piece) for piece in pieces]
    duration = segment.end - segment.start
    result: list[Segment] = []
    start = segment.start
    for text in texts:
        end = start + duration * len(text) / sum(map(len, texts))
        result.append(Segment(start, end, text))
        start = end
    return [*result[:-1], Segment(result[-1].start, segment.end, result[-1].text)]


def to_srt(segments: Sequence[Segment]) -> str:
    subtitles = [piece for segment in segments for piece in _subtitles(segment)]
    blocks = [
        f"{number}\n{_clock(s.start, ',')} --> {_clock(s.end, ',')}\n"
        + "\n".join(textwrap.wrap(s.text, _SUBTITLE_LINE_CHARS))
        for number, s in enumerate(subtitles, start=1)
    ]
    return "".join(f"{block}\n\n" for block in blocks)


def render(recording: Recording, format_name: str) -> str:
    """Return the recording's transcript in one of ``FORMATS``."""
    segments = recording.segments()
    match format_name:
        case "txt":
            return to_text(segments)
        case "md":
            return to_markdown(recording.meta, segments)
        case "srt":
            return to_srt(segments)
        case _:
            raise ValueError(f"unknown format {format_name!r}; use one of {', '.join(FORMATS)}")
