"""What the window shows while it records: level, live text, engine state and progress."""

import time
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from lecture_transcriber_app.core_client import CoreClient

_QUIET_DB = 60  # the level bar is empty at -60 dB and full at 0 dB


class RecorderController(QObject):
    changed = Signal()
    finished = Signal(str, str)  # the id and title of a recording that was saved

    def __init__(self, core: CoreClient) -> None:
        super().__init__(core)
        self._core = core
        self._recording = False
        self._starting = False  # start was pressed and the daemon has not answered yet
        self._stopping = False  # stop was pressed and the daemon has not finished the recording
        self._transcribing = False  # the final pass of the recording is running or waiting
        self._waiting = False  # ...and it is still waiting for its turn
        self._recording_id = ""
        self._started_at = 0.0  # milliseconds since the epoch, 0 when not recording
        self._level = 0.0
        self._live_text = ""  # the phrases that are finished
        self._partial = ""  # the phrase being spoken, which the recognizer may still change
        self._engine_state = ""
        self._progress = -1.0  # negative when no final pass is running
        self._message = ""
        core.eventReceived.connect(self._on_event)

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def recording(self) -> bool:
        return self._recording

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def starting(self) -> bool:
        return self._starting

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def stopping(self) -> bool:
        return self._stopping

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def transcribing(self) -> bool:
        return self._transcribing

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def waiting(self) -> bool:
        return self._waiting

    @Property(float, notify=changed)  # type: ignore[arg-type]
    def startedAt(self) -> float:
        return self._started_at

    @Property(float, notify=changed)  # type: ignore[arg-type]
    def level(self) -> float:
        return self._level

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def liveText(self) -> str:
        return self._live_text + self._partial

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def engineState(self) -> str:
        return self._engine_state

    @Property(float, notify=changed)  # type: ignore[arg-type]
    def progress(self) -> float:
        return self._progress

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def message(self) -> str:
        return self._message

    @Slot(str, str)
    def start(self, title: str, subject: str) -> None:
        """Start recording; ``subject`` is a subject id, or empty for none."""
        if self._starting or self._recording:
            return
        self._starting = True
        self.changed.emit()
        args = {"title": title, **({"subject": subject} if subject else {})}
        self._core.call("record.start", args, self._on_started)

    @Slot()
    def stop(self) -> None:
        if self._stopping:
            return
        self._stopping = True
        self.changed.emit()
        self._core.call("record.stop", {}, self._on_stopped)

    def _on_started(self, reply: dict[str, Any]) -> None:
        self._starting = False
        if reply["ok"]:
            self._recording_id = reply["result"]["id"]
            self._recording, self._live_text, self._partial, self._message = True, "", "", ""
            self._started_at = time.time() * 1000
        else:
            self._message = reply["error"]
        self.changed.emit()

    def _on_stopped(self, reply: dict[str, Any]) -> None:
        self._recording, self._stopping, self._level = False, False, 0.0
        self._started_at = 0.0
        self._message = "" if reply["ok"] else reply["error"]
        self.changed.emit()
        if reply["ok"]:
            self.finished.emit(reply["result"]["id"], reply["result"]["title"])

    def _on_event(self, event: dict[str, Any]) -> None:
        match event["event"]:
            case "level" if self._recording:
                self._level = min(1.0, max(0.0, 1 + event["db"] / _QUIET_DB))
            case "partial" if event["id"] == self._recording_id:
                text = event["text"].strip()
                self._partial = text + " " if text else ""
            case "segment" if event["id"] == self._recording_id and not event["final"]:
                self._live_text += event["text"].strip() + " "
                self._partial = ""
            case "progress" if event["stage"] == "final" and event["id"] == self._recording_id:
                self._progress = event["done"] / max(event["total"], 1.0)
            case "status" if event["id"] == self._recording_id:
                self._transcribing = event["status"] == "transcribing"
                if not self._transcribing:
                    self._progress = -1.0
            case "queue":
                waiting = any(
                    i["id"] == self._recording_id and i["state"] == "waiting"
                    for i in event["items"]
                )
                if waiting == self._waiting:
                    return
                self._waiting = waiting
            case "engine":
                self._engine_state = event["state"]
            case "error":
                self._message = event["message"]
            case _:
                return
        self.changed.emit()
