"""Runs the core CLI in a separate process and exposes its progress to QML."""

import os
from collections.abc import Sequence

from PySide6.QtCore import Property, QByteArray, QObject, QProcess, Signal, Slot

SAMPLE_ENV = "LECTURE_TRANSCRIBER_SAMPLE"


class EngineBridge(QObject):
    """Prototype backend: transcribes the audio file named by ``LECTURE_TRANSCRIBER_SAMPLE``."""

    statusChanged = Signal()

    def __init__(self, command: Sequence[str] = ("lecture-transcriber-core",)) -> None:
        super().__init__()
        self._command = command
        self._status = "Ready"
        self._process = QProcess(self)
        self._process.finished.connect(self._on_finished)
        self._process.errorOccurred.connect(self._on_error)

    @Property(str, notify=statusChanged)  # type: ignore[arg-type]
    def status(self) -> str:
        return self._status

    def _set_status(self, text: str) -> None:
        self._status = text
        self.statusChanged.emit()

    @Slot()
    def transcribeSample(self) -> None:
        sample = os.environ.get(SAMPLE_ENV)
        if not sample:
            self._set_status(f"Set {SAMPLE_ENV} to an audio file first.")
            return
        self._set_status("Transcribing...")
        program, *prefix = self._command
        args = [*prefix, "transcribe", sample, "--model", "tiny.en", "--language", "en"]
        self._process.start(program, args)

    def _on_finished(self) -> None:
        output = self._read(self._process.readAllStandardOutput())
        errors = self._read(self._process.readAllStandardError())
        # The last stderr line is the CLI's "error: ..." message when it fails.
        self._set_status(output or (errors.splitlines() or ["No output"])[-1])

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._set_status(f"Could not start {self._command[0]}")

    @staticmethod
    def _read(data: QByteArray) -> str:
        return bytes(data.data()).decode().strip()
