"""Subjects: named, optionally colored groups that recordings can be assigned to."""

import json
import re
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from lecture_transcriber_core.files import write_json_atomically
from lecture_transcriber_core.paths import subjects_path
from lecture_transcriber_core.settings import MAX_VOCABULARY_CHARS

DEFAULT_COLOR = "#1C7ED6"
_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
_FORMAT_VERSION = 1


@dataclass(slots=True)
class Subject:
    """``color`` is ``#RRGGBB``, or ``None`` for a subject without a color.

    ``vocabulary`` holds terms its lectures use, such as technical words in another language.
    """

    id: str
    name: str
    color: str | None = DEFAULT_COLOR
    vocabulary: str = ""


class SubjectStore:
    """The subjects, kept in one small JSON file."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @classmethod
    def default(cls) -> "SubjectStore":
        return cls(subjects_path())

    def subjects(self) -> list[Subject]:
        """Return every subject, sorted by name."""
        if not self._path.exists():
            return []
        data = json.loads(self._path.read_text(encoding="utf-8"))
        subjects = [Subject(**item) for item in data["subjects"]]
        return sorted(subjects, key=lambda subject: subject.name.casefold())

    def get(self, subject_id: str) -> Subject:
        for subject in self.subjects():
            if subject.id == subject_id:
                return subject
        raise ValueError(f"unknown subject {subject_id!r}")

    def create(self, name: str, color: str | None = DEFAULT_COLOR) -> Subject:
        subject = Subject(uuid.uuid4().hex, self._valid_name(name, None), self._valid_color(color))
        self._save([*self.subjects(), subject])
        return subject

    def update(self, subject_id: str, changes: dict[str, Any]) -> Subject:
        """Change ``name``, ``color`` and/or ``vocabulary``; ``ValueError`` for anything else."""
        unknown = set(changes) - {"name", "color", "vocabulary"}
        if unknown:
            raise ValueError(f"unknown subject fields: {', '.join(sorted(unknown))}")
        subject = self.get(subject_id)
        if "name" in changes:
            subject.name = self._valid_name(changes["name"], subject_id)
        if "color" in changes:
            subject.color = self._valid_color(changes["color"])
        if "vocabulary" in changes:
            if len(changes["vocabulary"]) > MAX_VOCABULARY_CHARS:
                raise ValueError(f"vocabulary must have at most {MAX_VOCABULARY_CHARS} characters")
            subject.vocabulary = changes["vocabulary"]
        self._save([s if s.id != subject_id else subject for s in self.subjects()])
        return subject

    def delete(self, subject_id: str) -> None:
        self.get(subject_id)
        self._save([s for s in self.subjects() if s.id != subject_id])

    def _valid_name(self, name: str, own_id: str | None) -> str:
        name = name.strip()
        if not name:
            raise ValueError("a subject needs a name")
        taken = {s.name.casefold() for s in self.subjects() if s.id != own_id}
        if name.casefold() in taken:
            raise ValueError(f"there is already a subject called {name!r}")
        return name

    @staticmethod
    def _valid_color(color: str | None) -> str | None:
        if color is not None and not _COLOR.fullmatch(color):
            raise ValueError("a color looks like #RRGGBB")
        return color

    def _save(self, subjects: list[Subject]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        data = {"version": _FORMAT_VERSION, "subjects": [asdict(s) for s in subjects]}
        write_json_atomically(self._path, data)
