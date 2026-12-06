"""Recordings on disk: one folder each, with a small JSON file describing it.

A folder holds ``recording.json``, the audio (``audio.wav`` while recording, ``audio.opus``
afterwards), ``live.jsonl`` (what the live transcription produced, one chunk per line) and
``transcript.json`` (the final transcript) and ``summary.md`` (the AI summary, if asked for).
"""

import json
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from lecture_transcriber_core.audio.wav_writer import repair_wav
from lecture_transcriber_core.engine.client import Segment
from lecture_transcriber_core.files import write_json_atomically, write_text_atomically
from lecture_transcriber_core.paths import recordings_dir

META_FILE = "recording.json"
_FORMAT_VERSION = 1


def _save_meta(folder: Path, meta: "RecordingMeta") -> None:
    write_json_atomically(folder / META_FILE, {"version": _FORMAT_VERSION, **asdict(meta)})


def _segment_to_json(segment: Segment) -> dict[str, Any]:
    return {"start": segment.start, "end": segment.end, "text": segment.text}


def _segment_from_json(data: dict[str, Any]) -> Segment:
    return Segment(data["start"], data["end"], data["text"])


@dataclass(slots=True)
class RecordingMeta:
    """What is known about a recording. ``status`` is recording, transcribing, done or failed."""

    id: str
    title: str
    created: str
    source: str  # "mic" or "import"
    status: str = "recording"
    duration_s: float = 0.0
    language: str = ""
    vocabulary: str = ""
    model: str = ""
    device: str = ""
    gaps: list[tuple[float, float]] = field(default_factory=list[tuple[float, float]])
    error: str | None = None
    subject: str | None = None


class Recording:
    """One recording's folder."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        data = json.loads((folder / META_FILE).read_text(encoding="utf-8"))
        data.pop("version", None)
        data["gaps"] = [(start, end) for start, end in data.get("gaps", [])]
        self.meta = RecordingMeta(**data)

    @property
    def wav_path(self) -> Path:
        return self.folder / "audio.wav"

    @property
    def opus_path(self) -> Path:
        return self.folder / "audio.opus"

    @property
    def live_path(self) -> Path:
        return self.folder / "live.jsonl"

    @property
    def transcript_path(self) -> Path:
        return self.folder / "transcript.json"

    @property
    def summary_path(self) -> Path:
        return self.folder / "summary.md"

    def save_meta(self) -> None:
        _save_meta(self.folder, self.meta)

    def write_summary(self, text: str) -> None:
        write_text_atomically(self.summary_path, text)

    def summary(self) -> str | None:
        """Return the AI summary, or ``None`` if none was made."""
        if not self.summary_path.exists():
            return None
        return self.summary_path.read_text(encoding="utf-8")

    def append_live(self, start_s: float, end_s: float, segments: list[Segment]) -> None:
        """Record the result for the chunk from ``start_s`` to ``end_s`` (even if it is empty)."""
        entry = {
            "start": start_s,
            "end": end_s,
            "segments": [_segment_to_json(s) for s in segments],
        }
        with self.live_path.open("a", encoding="utf-8") as live:
            live.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _live_entries(self) -> list[dict[str, Any]]:
        if not self.live_path.exists():
            return []
        entries: list[dict[str, Any]] = []
        for line in self.live_path.read_text(encoding="utf-8").splitlines():
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                break  # the last line was cut short by a crash
        return entries

    def live_segments(self) -> list[Segment]:
        return [_segment_from_json(s) for entry in self._live_entries() for s in entry["segments"]]

    def transcribed_until(self) -> float:
        """Return the second up to which the live transcription is complete."""
        entries = self._live_entries()
        return entries[-1]["end"] if entries else 0.0

    def write_transcript(self, segments: list[Segment]) -> None:
        data = {"version": _FORMAT_VERSION, "segments": [_segment_to_json(s) for s in segments]}
        write_json_atomically(self.transcript_path, data)

    def segments(self) -> list[Segment]:
        """Return the final transcript, or the live one if there is no final one yet."""
        if not self.transcript_path.exists():
            return self.live_segments()
        data = json.loads(self.transcript_path.read_text(encoding="utf-8"))
        return [_segment_from_json(s) for s in data["segments"]]


class RecordingStore:
    """All the recordings in a folder."""

    def __init__(self, root: Path) -> None:
        self._root = root

    @classmethod
    def default(cls) -> "RecordingStore":
        return cls(recordings_dir())

    def create(self, title: str, source: str) -> Recording:
        """Start a new recording named after the current time."""
        now = datetime.now().astimezone()
        recording_id = now.strftime("%Y-%m-%d_%H%M%S")
        suffix = 1
        while (self._root / recording_id).exists():
            suffix += 1
            recording_id = f"{now:%Y-%m-%d_%H%M%S}-{suffix}"
        folder = self._root / recording_id
        folder.mkdir(parents=True)
        meta = RecordingMeta(recording_id, title, now.isoformat(timespec="seconds"), source)
        _save_meta(folder, meta)
        return Recording(folder)

    def get(self, recording_id: str) -> Recording:
        return Recording(self._root / recording_id)

    def delete(self, recording_id: str) -> None:
        shutil.rmtree(self._root / recording_id)

    def recordings(self) -> list[Recording]:
        """Return every recording, newest first; folders without a valid description are skipped."""
        recordings: list[Recording] = []
        for folder in sorted(self._root.glob("*/"), reverse=True) if self._root.exists() else []:
            try:
                recordings.append(Recording(folder))
            except (OSError, ValueError, TypeError, KeyError):
                continue
        return recordings

    def repair_unfinished(self) -> list[Recording]:
        """Fix recordings cut short by a crash and return those that still need their final pass."""
        pending: list[Recording] = []
        for recording in self.recordings():
            if recording.meta.status == "recording":
                if recording.wav_path.exists():
                    recording.meta.duration_s = repair_wav(recording.wav_path)
                recording.meta.status = "transcribing"
                recording.save_meta()
            if recording.meta.status == "transcribing":
                pending.append(recording)
        return pending
