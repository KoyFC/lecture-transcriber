"""The subjects page: lists, creates, renames, recolors and deletes subjects."""

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from lecture_transcriber_app.core_client import CoreClient


class SubjectsController(QObject):
    changed = Signal()

    def __init__(self, core: CoreClient) -> None:
        super().__init__(core)
        self._core = core
        self._items: list[dict[str, str]] = []
        self._message = ""
        core.ready.connect(self.refresh)

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def items(self) -> list[dict[str, str]]:
        """The subjects as ``id``, ``name``, ``color`` (empty for no color) and ``vocabulary``."""
        return self._items

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def message(self) -> str:
        return self._message

    @Slot()
    def refresh(self) -> None:
        self._core.call("subjects.list", {}, self._on_list)

    @Slot(str)
    def create(self, name: str) -> None:
        self._send("subjects.create", {"name": name})

    @Slot(str, str)
    def rename(self, subject_id: str, name: str) -> None:
        self._send("subjects.update", {"id": subject_id, "name": name})

    @Slot(str, str)
    def setColor(self, subject_id: str, color: str) -> None:
        """Use ``color`` (``#RRGGBB``), or no color if it is empty."""
        self._send("subjects.update", {"id": subject_id, "color": color or None})

    @Slot(str, str)
    def setVocabulary(self, subject_id: str, vocabulary: str) -> None:
        self._send("subjects.update", {"id": subject_id, "vocabulary": vocabulary})

    @Slot(str)
    def remove(self, subject_id: str) -> None:
        self._send("subjects.delete", {"id": subject_id})

    def _send(self, command: str, args: dict[str, Any]) -> None:
        self._core.call(command, args, self._on_sent)

    def _on_sent(self, reply: dict[str, Any]) -> None:
        self._message = "" if reply["ok"] else reply["error"]
        if reply["ok"]:
            self.refresh()
        else:
            self.changed.emit()

    def _on_list(self, reply: dict[str, Any]) -> None:
        if reply["ok"]:
            self._items = [{**s, "color": s["color"] or ""} for s in reply["result"]]
            self.changed.emit()
