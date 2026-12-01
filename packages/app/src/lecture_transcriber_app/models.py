"""List models that QML shows: the recordings and the segments of one transcript."""

import html
from typing import Any

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    Signal,
    Slot,
)

from lecture_transcriber_app.core_client import CoreClient

Index = QModelIndex | QPersistentModelIndex
FIRST_ROLE = Qt.ItemDataRole.UserRole.value
NO_SUBJECT = "__none__"  # the filter value for the recordings that have no subject


def subject_args(subject: str) -> dict[str, Any]:
    """The daemon arguments that limit a request to ``subject`` (empty for all, ``NO_SUBJECT``)."""
    if subject == NO_SUBJECT:
        return {"unassigned": True}
    return {"subject": subject} if subject else {}


def clock(seconds: float) -> str:
    """Format a time as ``h:mm:ss``."""
    total = int(seconds)
    return f"{total // 3600}:{total % 3600 // 60:02d}:{total % 60:02d}"


def recording_details(meta: dict[str, Any]) -> dict[str, Any]:
    """The date, length and subject of a recording as the lists show them."""
    return {
        "created": (meta["created"] or "")[:16].replace("T", " "),
        "duration": clock(meta["duration_s"] or 0),
        "subjectName": meta["subject_name"] or "",
        "subjectColor": meta["subject_color"] or "",
    }


class RowsModel(QAbstractListModel):
    """A read-only list whose rows are dicts; each key is a role of the same name in QML."""

    def __init__(self, roles: list[str], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._roles = roles
        self._rows: list[dict[str, Any]] = []

    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        self.beginResetModel()
        self._rows = rows
        self.endResetModel()

    def rowCount(self, parent: Index = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def roleNames(self) -> dict[int, QByteArray]:
        return {
            index: QByteArray(role.encode())
            for index, role in enumerate(self._roles, start=FIRST_ROLE)
        }

    def data(self, index: Index, role: int = 0) -> Any:
        if not index.isValid():
            return None
        return self._rows[index.row()][self._roles[role - FIRST_ROLE]]


class RecordingsModel(RowsModel):
    """The recordings, most recent first; it reloads when one changes status."""

    loadedChanged = Signal()

    def __init__(self, core: CoreClient) -> None:
        super().__init__(
            [
                "id",
                "title",
                "created",
                "duration",
                "status",
                "subjectId",
                "subjectName",
                "subjectColor",
            ],
            core,
        )
        self._core = core
        self._subject = ""  # only the recordings of this subject; empty for all
        self._loaded = False
        core.eventReceived.connect(self._on_event)
        core.ready.connect(self.refresh)

    @Property(bool, notify=loadedChanged)  # type: ignore[arg-type]
    def loaded(self) -> bool:
        """Whether the list has been answered once; until then it is empty only for lack of time."""
        return self._loaded

    @Slot()
    def refresh(self) -> None:
        self._core.call("recordings.list", subject_args(self._subject), self._on_list)

    @Slot(str)
    def setFilter(self, subject: str) -> None:
        """Show only the recordings of the subject with this id, those with none (``NO_SUBJECT``),
        or all if it is empty."""
        self._subject = subject
        self.refresh()

    def _on_list(self, reply: dict[str, Any]) -> None:
        if reply["ok"]:
            self.set_rows([self._row(meta) for meta in reply["result"]])
        if not self._loaded:
            self._loaded = True
            self.loadedChanged.emit()

    def _on_event(self, event: dict[str, Any]) -> None:
        if event["event"] == "status":
            self.refresh()

    @staticmethod
    def _row(meta: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": meta["id"],
            "title": meta["title"],
            "status": meta["status"],
            "subjectId": meta["subject"] or "",
            **recording_details(meta),
        }


class SearchModel(RowsModel):
    """The transcript segments that match what was typed, best first."""

    def __init__(self, core: CoreClient) -> None:
        super().__init__(["id", "title", "color", "time", "start", "text"], core)
        self._core = core
        self._query = ""

    @Slot(str, str)
    def search(self, query: str, subject: str) -> None:
        """Look for ``query``, only in the subject with this id unless it is empty."""
        self._query = query.strip()
        if not self._query:
            self.set_rows([])
            return
        args = {"query": self._query, **subject_args(subject)}
        self._core.call("search", args, lambda reply: self._on_hits(self._query, reply))

    def _on_hits(self, query: str, reply: dict[str, Any]) -> None:
        if not reply["ok"] or query != self._query:
            return  # a newer search is already on its way
        self.set_rows([self._row(hit) for hit in reply["result"]])

    @staticmethod
    def _row(hit: dict[str, Any]) -> dict[str, Any]:
        marked = html.escape(hit["text"], quote=False)
        return {
            "id": hit["id"],
            "title": hit["title"],
            "color": hit["subject_color"] or "",
            "time": clock(hit["start"]),
            "start": hit["start"],
            "text": marked.replace("\x02", "<b>").replace("\x03", "</b>"),
        }


class TranscriptModel(RowsModel):
    """The segments of the recording that is open."""

    titleChanged = Signal()
    recordingIdChanged = Signal()
    subjectChanged = Signal()
    focusRowChanged = Signal()
    statusChanged = Signal()

    def __init__(self, core: CoreClient) -> None:
        super().__init__(["time", "text"], core)
        self._focus_row = -1
        self._focus_start = -1.0
        self._core = core
        self._title = ""
        self._recording_id = ""
        self._subject = ""
        self._status = ""
        core.eventReceived.connect(self._on_event)

    @Property(str, notify=statusChanged)  # type: ignore[arg-type]
    def status(self) -> str:
        """The open recording's status; its text is provisional (live) until it is ``done``."""
        return self._status

    def _on_event(self, event: dict[str, Any]) -> None:
        if event["event"] != "status" or event["id"] != self._recording_id:
            return
        if event["status"] == "done":
            self._focus_start = -1.0
            self._core.call("recording.get", {"id": self._recording_id}, self._on_recording)
        else:
            self._status = event["status"]
            self.statusChanged.emit()

    @Property(str, notify=subjectChanged)  # type: ignore[arg-type]
    def subject(self) -> str:
        """The id of the open recording's subject (empty for none)."""
        return self._subject

    @Slot(str)
    def setSubject(self, subject: str) -> None:
        args = {"id": self._recording_id, "subject": subject or None}
        self._core.call(
            "recording.set_subject", args, lambda reply: self._on_subject(reply, subject)
        )

    def _on_subject(self, reply: dict[str, Any], subject: str) -> None:
        if reply["ok"]:
            self._subject = subject
            self.subjectChanged.emit()

    @Property(str, notify=recordingIdChanged)  # type: ignore[arg-type]
    def recordingId(self) -> str:
        return self._recording_id

    @Property(str, notify=titleChanged)  # type: ignore[arg-type]
    def title(self) -> str:
        return self._title

    @Property(int, notify=focusRowChanged)  # type: ignore[arg-type]
    def focusRow(self) -> int:
        """The segment to show first: where a search result is; -1 for the start."""
        return self._focus_row

    @Slot(str, float)
    def open(self, recording_id: str, start: float) -> None:
        """Open a recording; ``start`` (seconds, or -1) is the moment to bring into view."""
        self._focus_start = start
        self._core.call("recording.get", {"id": recording_id}, self._on_recording)

    def _on_recording(self, reply: dict[str, Any]) -> None:
        if not reply["ok"]:
            return
        meta = reply["result"]["meta"]
        self._title, self._recording_id = meta["title"], meta["id"]
        self._subject = meta["subject"] or ""
        self._status = meta["status"]
        self.titleChanged.emit()
        self.recordingIdChanged.emit()
        self.subjectChanged.emit()
        self.statusChanged.emit()
        segments = reply["result"]["segments"]
        self.set_rows([{"time": clock(s["start"]), "text": s["text"]} for s in segments])
        self._focus_row = -1
        if self._focus_start >= 0:
            self._focus_row = next(
                (i for i, s in enumerate(segments) if s["start"] >= self._focus_start), -1
            )
        self.focusRowChanged.emit()
