"""Talks to the core daemon, a child process that speaks one JSON object per line."""

import json
import sys
from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import Property, QByteArray, QObject, QProcess, Signal

Reply = Callable[[dict[str, Any]], None]


def daemon_command() -> list[str]:
    """The command that starts the daemon: this program itself once it is compiled."""
    if "__compiled__" in globals():
        return [sys.argv[0], "--core-daemon"]
    return [sys.executable, "-m", "lecture_transcriber_core.daemon"]


class CoreClient(QObject):
    """Sends requests to the daemon and reports its replies and events.

    If the daemon dies, the requests waiting for a reply get an error and it is started again.
    """

    eventReceived = Signal(dict)
    statusChanged = Signal()
    ready = Signal()

    def __init__(self, command: Sequence[str] | None = None) -> None:
        super().__init__()
        self._command = list(command or daemon_command())
        self._status = "Starting..."
        self._pending: dict[int, Reply] = {}
        self._next_id = 1
        self._buffer = QByteArray()
        self._closing = False
        self._process = QProcess(self)
        self._process.readyReadStandardOutput.connect(self._on_output)
        self._process.finished.connect(self._on_finished)
        self._process.errorOccurred.connect(self._on_error)

    @Property(str, notify=statusChanged)  # type: ignore[arg-type]
    def status(self) -> str:
        return self._status

    def _set_status(self, text: str) -> None:
        self._status = text
        self.statusChanged.emit()

    def start(self) -> None:
        self._set_status("Starting...")
        program, *args = self._command
        self._process.start(program, args)
        self.call("setup.status", {}, self._on_ready)

    def call(self, cmd: str, args: dict[str, Any], on_reply: Reply) -> None:
        """Send a request; ``on_reply`` gets the whole reply (``ok``, ``result`` or ``error``)."""
        request_id = self._next_id
        self._next_id += 1
        self._pending[request_id] = on_reply
        line = json.dumps({"id": request_id, "cmd": cmd, "args": args}) + "\n"
        self._process.write(line.encode())

    def shutdown(self, timeout_ms: int = 15000) -> None:
        """Close the daemon's input, which makes it save a recording in progress, and wait."""
        self._closing = True
        self._process.closeWriteChannel()
        if not self._process.waitForFinished(timeout_ms):
            self._process.kill()
            self._process.waitForFinished()

    def _on_ready(self, reply: dict[str, Any]) -> None:
        self._set_status("Core ready" if reply["ok"] else f"Core error: {reply['error']}")
        if reply["ok"]:
            self.ready.emit()

    def _on_output(self) -> None:
        self._buffer.append(self._process.readAllStandardOutput())
        *lines, rest = bytes(self._buffer.data()).split(b"\n")
        self._buffer = QByteArray(rest)
        for line in lines:
            self._dispatch(json.loads(line))

    def _dispatch(self, message: dict[str, Any]) -> None:
        if "event" in message:
            self.eventReceived.emit(message)
        else:
            self._pending.pop(message["id"])(message)

    def _on_finished(self) -> None:
        if self._closing:
            return
        self._fail_pending("The core process stopped")
        self._set_status("The core process stopped; restarting...")
        self.start()

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._fail_pending(f"Could not start {self._command[0]}")
            self._set_status(f"Could not start {self._command[0]}")

    def _fail_pending(self, message: str) -> None:
        pending, self._pending = self._pending, {}
        for on_reply in pending.values():
            on_reply({"ok": False, "error": message})
