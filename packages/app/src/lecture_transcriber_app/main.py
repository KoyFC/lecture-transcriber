"""Application entry point."""

import sys
from pathlib import Path

MAIN_QML = Path(__file__).parent / "qml" / "Main.qml"


def main() -> int:
    """Open the window and run until it is closed; with ``--core-daemon``, run the core daemon."""
    if "--core-daemon" in sys.argv:
        from lecture_transcriber_core.daemon import main as daemon_main

        return daemon_main([])

    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle

    from lecture_transcriber_app.context import context_objects
    from lecture_transcriber_app.core_client import CoreClient

    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    core = CoreClient()
    objects = context_objects(core)  # kept alive here, or QML sees null
    for name, value in objects.items():
        engine.rootContext().setContextProperty(name, value)
    engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
    if not engine.rootObjects():
        return 1
    app.aboutToQuit.connect(core.shutdown)
    core.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
