"""Application entry point."""

import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from lecture_transcriber_app.engine_bridge import EngineBridge

MAIN_QML = Path(__file__).parent / "qml" / "Main.qml"


def main() -> int:
    """Open the window and run until it is closed."""
    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    bridge = EngineBridge()
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
    if not engine.rootObjects():
        return 1
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
