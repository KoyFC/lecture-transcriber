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
        "subjectId": meta.get("subject") or "",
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

    def update_rows(self, rows: list[dict[str, Any]]) -> None:
        """Show ``rows`` (each with an ``id``) by removing, inserting and moving only what differs,
        so that a view keeps its scroll position and its delegates."""
        wanted = [row["id"] for row in rows]
        for index in reversed(range(len(self._rows))):
            if self._rows[index]["id"] not in wanted:
                self.beginRemoveRows(QModelIndex(), index, index)
                del self._rows[index]
                self.endRemoveRows()
        for index, row in enumerate(rows):
            have = [r["id"] for r in self._rows]
            if row["id"] in have[index:]:
                self._move(have.index(row["id"], index), index)
                if self._rows[index] != row:
                    self._rows[index] = row
                    self._changed(index)
            else:
                self.beginInsertRows(QModelIndex(), index, index)
                self._rows.insert(index, row)
                self.endInsertRows()

    def _move(self, source: int, target: int) -> None:
        if source == target:
            return
        before = target + 1 if target > source else target  # Qt wants the row it goes in front of
        self.beginMoveRows(QModelIndex(), source, source, QModelIndex(), before)
        self._rows.insert(target, self._rows.pop(source))
        self.endMoveRows()

    def _changed(self, index: int) -> None:
        cell = self.index(index)
        self.dataChanged.emit(cell, cell)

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


class QueueModel(RowsModel):
    """The queue, running one first. Rows are changed in place, never reset, so a row that is being
    dragged keeps its delegate while the others move around it."""

    runningCountChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(
            [
                "id",
                "title",
                "state",
                "progress",
                "created",
                "duration",
                "subjectId",
                "subjectName",
                "subjectColor",
            ],
            parent,
        )

    @Property(int, notify=runningCountChanged)  # type: ignore[arg-type]
    def runningCount(self) -> int:
        """How many rows at the top are running: where the waiting ones start."""
        return self._running_count()

    def _running_count(self) -> int:
        return sum(1 for row in self._rows if row["state"] == "running")

    def rows(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self._rows]

    def update(self, rows: list[dict[str, Any]]) -> None:
        self.update_rows(rows)
        self.runningCountChanged.emit()

    def set_progress(self, recording_id: str, progress: float) -> None:
        for index, row in enumerate(self._rows):
            if row["id"] == recording_id and row["progress"] != progress:
                row["progress"] = progress
                self._changed(index)

    def move_waiting(self, recording_id: str, position: int) -> None:
        """Put a waiting row at ``position`` among the waiting ones (0 is the next to run)."""
        ids = [row["id"] for row in self._rows]
        if recording_id in ids:
            self._move(ids.index(recording_id), self._running_count() + position)

    def waiting_position(self, recording_id: str) -> int:
        """Where a row is among the waiting ones; -1 if it is not here."""
        ids = [row["id"] for row in self._rows]
        return ids.index(recording_id) - self._running_count() if recording_id in ids else -1


class RecordingsModel(RowsModel):
    """The recordings, most recent first; it reloads when one changes status, in place."""

    loadedChanged = Signal()
    latestChanged = Signal()

    def __init__(self, core: CoreClient, status: str = "", limit: int = 0) -> None:
        """``status`` and ``limit``, if given, keep only the recordings with that status, and
        only the first ``limit`` of them."""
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
        self._status = status
        self._limit = limit
        self._subject = ""  # only the recordings of this subject; empty for all
        self._loaded = False
        core.eventReceived.connect(self._on_event)
        core.ready.connect(self.refresh)

    @Property(bool, notify=loadedChanged)  # type: ignore[arg-type]
    def loaded(self) -> bool:
        """Whether the list has been answered once; until then it is empty only for lack of time."""
        return self._loaded

    @Property("QVariantMap", notify=latestChanged)  # type: ignore[arg-type]
    def latest(self) -> dict[str, Any]:
        """The first row, or the same keys with empty values when there are no recordings."""
        return self._rows[0] if self._rows else dict.fromkeys(self._roles, "")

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
            metas = [m for m in reply["result"] if not self._status or m["status"] == self._status]
            self.update_rows([self._row(meta) for meta in metas[: self._limit or None]])
            self.latestChanged.emit()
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
    summaryChanged = Signal()

    def __init__(self, core: CoreClient) -> None:
        super().__init__(["time", "text"], core)
        self._focus_row = -1
        self._focus_start = -1.0
        self._core = core
        self._title = ""
        self._recording_id = ""
        self._subject = ""
        self._status = ""
        self._summary = ""
        self._summarizing = False
        self._summary_error = ""
        core.eventReceived.connect(self._on_event)

    @Property(str, notify=statusChanged)  # type: ignore[arg-type]
    def status(self) -> str:
        """The open recording's status; its text is provisional (live) until it is ``done``."""
        return self._status

    @Property(str, notify=summaryChanged)  # type: ignore[arg-type]
    def summary(self) -> str:
        """The open recording's AI summary in Markdown; empty if it has none."""
        return self._summary

    @Property(bool, notify=summaryChanged)  # type: ignore[arg-type]
    def summarizing(self) -> bool:
        return self._summarizing

    @Property(str, notify=summaryChanged)  # type: ignore[arg-type]
    def summaryError(self) -> str:
        """Why the last summary could not be made; empty if it could."""
        return self._summary_error

    @Slot()
    def summarize(self) -> None:
        self._core.call("summary.generate", {"id": self._recording_id}, self._on_summarized)

    def _on_summarized(self, reply: dict[str, Any]) -> None:
        if not reply["ok"]:  # also what the core refuses before it starts
            self._summarizing = False
            self._summary_error = reply["error"]
            self.summaryChanged.emit()

    def _on_summary_event(self, event: dict[str, Any]) -> None:
        if event["status"] == "generating":
            self._summarizing, self._summary_error = True, ""
            self.summaryChanged.emit()
        elif event["status"] == "failed":
            self._summarizing, self._summary_error = False, event["error"]
            self.summaryChanged.emit()
        else:
            self._core.call("recording.get", {"id": self._recording_id}, self._on_recording)

    def _on_event(self, event: dict[str, Any]) -> None:
        if event.get("id") != self._recording_id:
            return
        if event["event"] == "summary":
            self._on_summary_event(event)
            return
        if event["event"] != "status":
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
        self._summary = reply["result"].get("summary") or ""
        self._summarizing, self._summary_error = False, ""
        self.summaryChanged.emit()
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
