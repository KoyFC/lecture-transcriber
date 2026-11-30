"""What the buttons of the window ask the core to do with files."""

from pathlib import PurePath
from typing import Any

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_core.export import FORMATS


class Actions(QObject):
    messageChanged = Signal()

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
