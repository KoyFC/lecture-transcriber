"""The transcription queue: what runs, what waits and how far the running one is."""

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.models import recording_details


class QueueController(QObject):
    changed = Signal()

    def __init__(self, core: CoreClient) -> None:
        super().__init__(core)
        self._core = core
        self._items: list[dict[str, Any]] = []
        self._pending: list[dict[str, Any]] = []
        self._done = 0
        self._progress = -1.0  # of the running one; negative while its length is unknown
        core.ready.connect(self.refresh)
        core.eventReceived.connect(self._on_event)

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def items(self) -> list[dict[str, Any]]:
        """The running recording first, then the waiting ones in the order they will run, as
        ``id``, ``title``, ``state`` (``running`` or ``waiting``), ``progress`` and the
        ``created``, ``duration`` and subject of the recording."""
        return [
            {**item, **recording_details(item), "progress": self._progress_of(item)}
            for item in self._items
        ]

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def pending(self) -> list[dict[str, Any]]:
        """The recordings left out of the queue, with the same keys as ``items``."""
        return [{**item, **recording_details(item)} for item in self._pending]

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def active(self) -> bool:
        return bool(self._items)

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def label(self) -> str:
        """For example ``Transcribing 1 / 3``: the one running, of all those since the queue
        last was empty; ``Queue empty`` when nothing runs or is left out."""
        if not self._items:
            return f"{len(self._pending)} to transcribe" if self._pending else "Queue empty"
        return f"Transcribing {self._done + 1} / {self._done + len(self._items)}"

    @Property(float, notify=changed)  # type: ignore[arg-type]
    def progress(self) -> float:
        return self._progress

    @Slot()
    def refresh(self) -> None:
        self._core.call("queue.list", {}, self._on_list)

    @Slot(str, int)
    def move(self, recording_id: str, position: int) -> None:
        """Put a waiting recording at ``position`` among the waiting ones (0 runs next)."""
        self._core.call("queue.move", {"id": recording_id, "position": position}, lambda _: None)

    @Slot(str)
    def remove(self, recording_id: str) -> None:
        """Leave a waiting recording out of the queue."""
        self._core.call("queue.remove", {"id": recording_id}, lambda _: None)

    @Slot(str)
    def add(self, recording_id: str) -> None:
        """Queue a recording that was left out."""
        self._core.call("recording.retry", {"id": recording_id}, lambda _: None)

    def _progress_of(self, item: dict[str, Any]) -> float:
        return self._progress if item["state"] == "running" else -1.0

    def _on_list(self, reply: dict[str, Any]) -> None:
        if reply["ok"]:
            self._set(reply["result"])

    def _set(self, state: dict[str, Any]) -> None:
        running = self._running_id(self._items)
        self._items, self._done, self._pending = state["items"], state["done"], state["pending"]
        if self._running_id(self._items) != running:
            self._progress = -1.0
        self.changed.emit()

    @staticmethod
    def _running_id(items: list[dict[str, Any]]) -> str:
        return next((item["id"] for item in items if item["state"] == "running"), "")

    def _on_event(self, event: dict[str, Any]) -> None:
        match event["event"]:
            case "queue":
                self._set(event)
            case "progress" if event["stage"] in ("final", "decode"):
                if event["id"] != self._running_id(self._items):
                    return
                final = event["stage"] == "final"
                self._progress = event["done"] / max(event["total"], 1.0) if final else -1.0
                self.changed.emit()
