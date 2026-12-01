import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no display needed

import pytest
from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle

from lecture_transcriber_app.context import context_objects
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.main import MAIN_QML

QML = MAIN_QML.parent
# The pages are loaded with data in test_list_models.py and the wizard (a Popup) with the window.
PARTS = sorted(p for d in ("controls", "recording") for p in (QML / d).glob("*.qml"))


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


@pytest.mark.parametrize(("appearance", "background"), [("light", "#ffffff"), ("dark", "#0f1114")])
def test_the_window_loads_in_each_appearance_without_warnings(
    qt_app: QGuiApplication, appearance: str, background: str
) -> None:
    engine, objects, warnings = engine_with_context()
    engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
    assert engine.rootObjects()
    objects["settings"]._values = {"appearance": appearance}  # type: ignore[attr-defined]
    objects["settings"].changed.emit()  # type: ignore[attr-defined]
    qt_app.processEvents()
    assert engine.rootObjects()[0].property("color").name() == background
    assert warnings == []


@pytest.mark.parametrize("path", PARTS, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_each_part_loads_without_warnings(qt_app: QGuiApplication, path: Path) -> None:
    engine, _objects, warnings = engine_with_context()
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
    item = component.create()
    assert item is not None, component.errorString()
    qt_app.processEvents()
    assert warnings == []


def test_a_bar_that_stops_being_indeterminate_fills_from_the_left(qt_app: QGuiApplication) -> None:
    engine, _objects, _warnings = engine_with_context()
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(QML / "controls" / "AppProgressBar.qml"))
    )
    bar = component.create()
    assert bar is not None, component.errorString()
    fill = bar.findChild(QObject, "fill")
    assert fill is not None
    bar.setProperty("width", 200)  # the slide has nowhere to go in a bar without width
    bar.setProperty("indeterminate", True)
    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline:
        qt_app.processEvents()
    assert fill.property("x") != 0  # the segment slides while it is indeterminate

    bar.setProperty("indeterminate", False)
    for _ in range(20):
        qt_app.processEvents()
        time.sleep(0.01)

    assert fill.property("x") == 0


def test_a_menu_item_shows_its_icon_only_when_it_has_one(qt_app: QGuiApplication) -> None:
    engine, _objects, warnings = engine_with_context()
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(QML / "controls" / "AppMenuItem.qml")))
    item = component.create()
    assert item is not None, component.errorString()
    icon = next(
        c for c in item.property("contentItem").childItems() if c.property("glyph") is not None
    )
    assert not icon.isVisible()

    item.setProperty("glyph", "trash")
    assert icon.property("source").toString().endswith("trash.svg")
    assert warnings == []


def test_the_deploy_spec_lists_every_qml_file() -> None:
    spec = (QML.parents[2] / "pysidedeploy.spec").read_text()
    listed = next(line for line in spec.splitlines() if line.startswith("qml_files = "))
    found = {p.relative_to(QML).as_posix() for p in QML.rglob("*.qml")}
    assert set(listed.removeprefix("qml_files = ").split(",")) == {f"qml/{f}" for f in found}
