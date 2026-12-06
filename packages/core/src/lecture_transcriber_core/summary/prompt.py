"""What the AI is asked, and how a transcript is given to it."""

from collections.abc import Sequence

from lecture_transcriber_core.engine.client import Segment

SYSTEM_PROMPT = """You summarize a university lecture from its automatic transcript.
Write the summary in the same language as the transcript, in Markdown:
- Start with a one-paragraph overview.
- Then one "## " section per topic, in the order the lecture covered them, with the key points
  as bullets and important terms in **bold**.
- End with a "## Mentioned dates and tasks" section listing every exam, assignment, deadline or
  announcement the lecturer mentioned, with its date if one was given (keep relative dates as
  said, such as "next Tuesday"); write "None mentioned." if there are none.
Cover the whole lecture, not only its start. The transcript may contain recognition errors:
infer the intended word from context, and do not invent content that is not in the transcript.
Output only the summary."""


def _clock(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def transcript_text(segments: Sequence[Segment]) -> str:
    """One line per segment, ``[mm:ss] text`` (``[h:mm:ss]`` from the first hour on)."""
    return "\n".join(f"[{_clock(s.start)}] {s.text.strip()}" for s in segments)
