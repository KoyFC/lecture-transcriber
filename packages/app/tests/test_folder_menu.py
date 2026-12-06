import json
import os
import sys
import time
from collections.abc import Callable
from typing import Any, cast

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QObject, QPoint, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlExpression
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from lecture_transcriber_app.context import context_objects
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.main import MAIN_QML

RECORDING = {
    "id": "r1",
    "title": "Lecture",
    "created": "2026-12-01T09:30:00",
    "duration_s": 60.0,
    "status": "done",
    "subject": None,
    "subject_name": None,
    "subject_color": None,
}
SCRIPT = f"""
import sys, json
recording = json.loads({json.dumps(json.dumps(RECORDING))})
def send(message):
    print(json.dumps(message), flush=True)
for line in sys.stdin:
    r = json.loads(line)
    result = {{}}
    if r['cmd'] == 'recordings.list':
        result = [recording]
    elif r['cmd'] == 'setup.status':
        result = {{'engine_installed': True, 'model_installed': True}}
    elif r['cmd'] in ('subjects.list', 'devices.microphones'):
        result = []
    elif r['cmd'] == 'queue.list':
        result = {{'items': [], 'done': 0, 'pending': []}}
    send({{'id': r['id'], 'ok': True, 'result': result}})
"""


@pytest.fixture(scope="module")
def qt_app() -> QGuiApplication:
    return QGuiApplication.instance() or QGuiApplication(sys.argv)  # type: ignore[return-value]


def wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 10
    while not condition() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert condition()


class Window:
    def __init__(self) -> None:
        QQuickStyle.setStyle("Basic")
        self.core = CoreClient([sys.executable, "-c", SCRIPT])
        self.objects = context_objects(self.core)
        self.engine = QQmlApplicationEngine()
        for name, value in self.objects.items():
            self.engine.rootContext().setContextProperty(name, value)
        self.engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
        self.window = cast(QQuickWindow, self.engine.rootObjects()[0])
        self.window.show()
        self.core.start()

    def show(self, section: str) -> None:
        context = self.engine.contextForObject(self.window)
        QQmlExpression(context, self.window, f"show('{section}')").evaluate()
        QTest.qWait(100)

    def item(self, name: str) -> QQuickItem:
        pending = [self.window.contentItem()]
        while pending:
            item = pending.pop()
            if item.objectName() == name and item.isVisible():
                return item
            pending += item.childItems()
        raise AssertionError(f"no visible item {name!r}")

    def menu(self, name: str) -> QObject:
        found = self.window.findChild(QObject, name)
        assert found is not None
        return found

    def is_open(self, name: str) -> bool:
        return bool(self.menu(name).property("visible"))

    def right_click(self, x: float, y: float) -> None:
        QTest.mouseClick(
            self.window,
            Qt.MouseButton.RightButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(int(x), int(y)),
        )
        QTest.qWait(100)

    def on(self, item: QQuickItem, x: float, y: float) -> tuple[float, float]:
        """A point of the window: ``x`` and ``y`` from the top left corner of ``item``."""
        point = item.mapToScene(QPoint(0, 0).toPointF())
        return point.x() + x, point.y() + y

    def close_menus(self) -> None:
        QTest.keyClick(self.window, Qt.Key.Key_Escape)
        QTest.qWait(100)


# For each page: the row to right-click and an item with empty space just above it.
PAGES = [
    ("home", "latestRecording", "latestRecording"),
    ("recordings", "recordingsList", "recordingsList"),
    ("queue", "historyRow", "queueList"),
]


def row_point(page: Window, row: str) -> tuple[float, float]:
    item = page.item(row)
    return page.on(item, item.width() / 2, min(item.height() / 2, 24))


def gap_point(page: Window, above: str) -> tuple[float, float]:
    """A point of the page where nothing is: in the gap just above ``above``."""
    return page.on(page.item(above), 4, -3)


@pytest.mark.parametrize(("section", "row", "above"), PAGES)
def test_a_right_click_on_a_row_opens_its_menu_and_not_the_folder_menu(
    qt_app: QGuiApplication, section: str, row: str, above: str
) -> None:
    page = Window()
    wait_until(lambda: page.objects["latest"].rowCount() == 1)  # type: ignore[attr-defined]
    page.show(section)
    wait_until(lambda: page.window.findChild(QObject, "recordingMenu") is not None)
    page.right_click(*row_point(page, row))
    assert page.is_open("recordingMenu")
    assert not page.is_open("folderMenu")
    page.core.shutdown()


@pytest.mark.parametrize(("section", "row", "above"), PAGES)
def test_a_right_click_on_empty_space_opens_the_folder_menu(
    qt_app: QGuiApplication, section: str, row: str, above: str
) -> None:
    page = Window()
    wait_until(lambda: page.objects["latest"].rowCount() == 1)  # type: ignore[attr-defined]
    page.show(section)
    wait_until(lambda: page.window.findChild(QObject, "folderMenu") is not None)
    page.right_click(*gap_point(page, above))
    assert page.is_open("folderMenu")
    assert not page.is_open("recordingMenu")
    page.core.shutdown()


def test_home_has_an_open_folder_button(qt_app: QGuiApplication) -> None:
    page = Window()
    page.show("home")
    assert page.item("openFolder").isVisible()
    page.core.shutdown()


def test_the_transcript_has_a_show_in_folder_button(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: page.objects["latest"].rowCount() == 1)  # type: ignore[attr-defined]
    page.show("home")
    cast(Any, page.window).openRecording("r1", -1)
    QTest.qWait(200)
    assert page.item("showInFolder").isVisible()
    page.core.shutdown()
