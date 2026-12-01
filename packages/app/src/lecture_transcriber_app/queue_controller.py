"""The transcription queue: what runs, what waits and how far the running one is."""

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.models import QueueModel, recording_details


class QueueController(QObject):
    changed = Signal()

    def __init__(self, core: CoreClient) -> None:
        super().__init__(core)
        self._core = core
        self._items: list[dict[str, Any]] = []
        self._model = QueueModel(self)
        self._dragging = False  # while a card is dragged, the lists of the core wait
        self._moved = False  # whether the dragged card has been put somewhere else
        self._deferred: dict[str, Any] | None = None  # the newest state that came while dragging
        self._pending: list[dict[str, Any]] = []
        self._done = 0
        self._progress = -1.0  # of the running one; negative while its length is unknown
        core.ready.connect(self.refresh)
        core.eventReceived.connect(self._on_event)

    @Property(QObject, constant=True)  # type: ignore[arg-type]
    def items(self) -> QueueModel:
        """The running recording first, then the waiting ones in the order they will run, with
        ``id``, ``title``, ``state`` (``running`` or ``waiting``), ``progress`` and the
        ``created``, ``duration`` and subject of the recording."""
        return self._model

    def _rows(self) -> list[dict[str, Any]]:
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

    @Slot()
    def beginDrag(self) -> None:
        """A card is being dragged: the queue starts no transcription until it is dropped."""
        self._dragging, self._moved = True, False
        self._core.call("queue.hold", {}, lambda _: None)

    @Slot(str, int)
    def previewMove(self, recording_id: str, position: int) -> None:
        """Show a waiting recording at ``position`` among the waiting ones, while it is dragged."""
        self._model.move_waiting(recording_id, position)
        self._moved = True

    @Slot(str)
    def endDrag(self, recording_id: str) -> None:
        """The card was dropped: ask the core for the place it was left in, then release the queue."""
        position = self._model.waiting_position(recording_id)
        if self._moved and position >= 0:
            args = {"id": recording_id, "position": position}
            self._core.call("queue.move", args, self._on_dropped)
        else:
            self._finish_drag()
        self._core.call("queue.release", {}, lambda _: None)

    def _on_dropped(self, reply: dict[str, Any]) -> None:
        self._finish_drag()
        if not reply["ok"]:  # for example, the recording had started to run
            self.refresh()

    def _finish_drag(self) -> None:
        self._dragging = False
        if self._deferred is not None:
            state, self._deferred = self._deferred, None
            self._apply(state)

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
        if self._dragging:
            self._deferred = state
        else:
            self._apply(state)

    def _apply(self, state: dict[str, Any]) -> None:
        running = self._running_id(self._items)
        self._items, self._done, self._pending = state["items"], state["done"], state["pending"]
        if self._running_id(self._items) != running:
            self._progress = -1.0
        self._model.update(self._rows())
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
                self._model.set_progress(event["id"], self._progress)
                self.changed.emit()
