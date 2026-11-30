import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no display needed

import pytest
from PySide6.QtCore import QObject, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle

from lecture_transcriber_app.context import context_objects
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.main import MAIN_QML

QML = MAIN_QML.parent
PARTS = sorted(p for d in ("controls", "recording", "pages") for p in (QML / d).glob("*.qml"))


@pytest.fixture(scope="module")
def qt_app() -> QGuiApplication:
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication(sys.argv)  # type: ignore[return-value]


def engine_with_context() -> tuple[QQmlApplicationEngine, dict[str, QObject], list[str]]:
    engine = QQmlApplicationEngine()
    objects = context_objects(CoreClient())  # never started; the caller keeps it alive
    for name, value in objects.items():
        engine.rootContext().setContextProperty(name, value)
    warnings: list[str] = []
    engine.warnings.connect(lambda found: warnings.extend(w.toString() for w in found))
    return engine, objects, warnings


@pytest.mark.parametrize("scheme", [Qt.ColorScheme.Light, Qt.ColorScheme.Dark])
def test_the_window_loads_without_warnings(qt_app: QGuiApplication, scheme: Qt.ColorScheme) -> None:
    qt_app.styleHints().setColorScheme(scheme)
    engine, _objects, warnings = engine_with_context()
    engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
    assert engine.rootObjects()
    qt_app.processEvents()
    assert warnings == []


@pytest.mark.parametrize("path", PARTS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_each_part_loads_without_warnings(qt_app: QGuiApplication, path: Path) -> None:
    engine, _objects, warnings = engine_with_context()
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
    item = component.create()
    assert item is not None, component.errorString()
    qt_app.processEvents()
    assert warnings == []
