import sys
from PySide6.QtCore import Property, QObject, QProcess, QTimer, Signal
from PySide6.QtGui import QGuiApplication


class Client(QObject):
    statusChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._status = "x"
        self._process = QProcess(self)
        self._process.finished.connect(self._on_finished)

    @Property(str, notify=statusChanged)
    def status(self) -> str:
        return self._status

    def _on_finished(self) -> None:
        pass


print("start", flush=True)
app = QGuiApplication(sys.argv)
print("app", flush=True)
c = Client()
print("client ok", flush=True)
QTimer.singleShot(100, app.quit)
sys.exit(app.exec())
