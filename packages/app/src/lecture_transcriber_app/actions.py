"""What the buttons of the window ask the core to do with files."""

from pathlib import PurePath
from typing import Any

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_core.export import FORMATS
from lecture_transcriber_core.paths import recordings_dir


class Actions(QObject):
    messageChanged = Signal()
    recordingsChanged = Signal()  # a recording was renamed, deleted or given another subject

    def __init__(self, core: CoreClient) -> None:
        super().__init__(core)
        self._core = core
        self._message = ""

    @Property(str, notify=messageChanged)  # type: ignore[arg-type]
    def message(self) -> str:
        return self._message

    def _show(self, reply: dict[str, Any]) -> None:
        self._message = "" if reply["ok"] else reply["error"]
        self.messageChanged.emit()

    def _show_edit(self, reply: dict[str, Any]) -> None:
        self._show(reply)
        self.recordingsChanged.emit()

    @Slot(str, str)
    def renameRecording(self, recording_id: str, title: str) -> None:
        self._core.call("recording.rename", {"id": recording_id, "title": title}, self._show_edit)

    @Slot(str)
    def deleteRecording(self, recording_id: str) -> None:
        self._core.call("recording.delete", {"id": recording_id}, self._show_edit)

    @Slot(str, str)
    def setRecordingSubject(self, recording_id: str, subject: str) -> None:
        """Give the recording the subject with this id, or none if ``subject`` is empty."""
        args = {"id": recording_id, "subject": subject or None}
        self._core.call("recording.set_subject", args, self._show_edit)

    @Slot()
    def openRecordingsFolder(self) -> None:
        """Show the folder that holds every recording, in the file manager."""
        recordings_dir().mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(recordings_dir())))

    @Slot(str)
    def openRecordingFolder(self, recording_id: str) -> None:
        """Show the folder of one recording (its audio and transcript), in the file manager."""
        folder = recordings_dir() / recording_id
        if folder.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        else:
            self._show({"ok": False, "error": "This recording has no folder"})

    @Slot(QUrl, str)
    def importFile(self, url: QUrl, subject: str) -> None:
        """Import a file; ``subject`` is a subject id, or empty for none."""
        args = {"path": url.toLocalFile(), **({"subject": subject} if subject else {})}
        self._core.call("import", args, self._show)

    @Slot(str, QUrl)
    def exportTranscript(self, recording_id: str, url: QUrl) -> None:
        """Write the transcript in the format the file name's extension asks for."""
        path = url.toLocalFile()
        format_ = PurePath(path).suffix.lstrip(".").lower()
        if format_ not in FORMATS:
            self._show({"ok": False, "error": f"Use one of: {', '.join(FORMATS)}"})
            return
        args = {"id": recording_id, "format": format_, "path": path}
        self._core.call("export", args, self._show)
