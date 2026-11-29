import re
from pathlib import Path

import pytest

from lecture_transcriber_core.engine.client import Segment
from lecture_transcriber_core.export import render, to_markdown, to_srt, to_text
from lecture_transcriber_core.recordings import RecordingMeta, RecordingStore

SEGMENTS = [
    Segment(1.0, 3.0, "Welcome to the course."),
    Segment(3.5, 6.0, "Today we start with limits."),
    Segment(20.0, 23.0, "Any questions?"),
    Segment(400.0, 402.0, "Let us continue."),
]


def test_text_groups_sentences_into_paragraphs_at_long_pauses() -> None:
    assert to_text(SEGMENTS) == (
        "Welcome to the course. Today we start with limits.\n\n"
        "Any questions?\n\n"
        "Let us continue.\n\n"
    )


def test_a_long_paragraph_is_split_at_the_end_of_a_sentence() -> None:
    sentence = "This sentence is exactly fifty characters long ok."
    segments = [Segment(i * 3.0, i * 3.0 + 2.0, sentence) for i in range(30)]
    paragraphs = to_text(segments).strip().split("\n\n")
    assert len(paragraphs) == 3
    assert all(p.endswith(".") and len(p) >= 600 for p in paragraphs[:-1])


def test_markdown_has_a_title_a_date_and_a_timestamp_every_five_minutes() -> None:
    meta = RecordingMeta("id", "Calculus I", "2026-12-01T09:30:00+01:00", "mic")
    assert to_markdown(meta, SEGMENTS) == (
        "# Calculus I\n\n"
        "*2026-12-01*\n\n"
        "**[00:00:01]**\n\n"
        "Welcome to the course. Today we start with limits.\n\n"
        "Any questions?\n\n"
        "**[00:06:40]**\n\n"
        "Let us continue.\n"
    )


def test_srt_numbers_and_times_the_subtitles() -> None:
    assert to_srt(SEGMENTS[:2]) == (
        "1\n00:00:01,000 --> 00:00:03,000\nWelcome to the course.\n\n"
        "2\n00:00:03,500 --> 00:00:06,000\nToday we start with limits.\n\n"
    )


def test_long_segments_become_short_subtitles_that_cover_the_same_time() -> None:
    text = "This is a rather long sentence that goes on and on, " * 4
    blocks = to_srt([Segment(10.0, 30.0, text.strip())]).strip().split("\n\n")
    assert len(blocks) >= 3
    spans = [re.findall(r"(\d\d):(\d\d):(\d\d),(\d{3})", b.splitlines()[1]) for b in blocks]
    seconds = [
        [int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000 for h, m, s, ms in span]
        for span in spans
    ]
    assert seconds[0][0] == 10.0
    assert seconds[-1][1] == pytest.approx(30.0, abs=0.01)
    assert all(end - start <= 7.01 for start, end in seconds)
    for block in blocks:
        lines = block.splitlines()[2:]
        assert len(lines) <= 2
        assert all(len(line) <= 42 for line in lines)
    joined = " ".join(" ".join(b.splitlines()[2:]) for b in blocks)
    assert joined == text.strip()


def test_render_reads_the_recording_and_rejects_unknown_formats(tmp_path: Path) -> None:
    recording = RecordingStore(tmp_path).create("Lecture", "mic")
    recording.write_transcript(SEGMENTS[:1])
    assert render(recording, "txt") == "Welcome to the course.\n\n"
    with pytest.raises(ValueError, match="unknown format"):
        render(recording, "pdf")
