import os
import sys
import time
from collections.abc import Callable
from typing import cast

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Q_ARG, QCoreApplication, QMetaObject, QPoint, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from lecture_transcriber_app.context import context_objects
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.main import MAIN_QML

SCRIPT = """
import sys, json
def send(message):
    print(json.dumps(message), flush=True)
calls = []
for line in sys.stdin:
    r = json.loads(line)
    calls.append([r['cmd'], r['args']])
    result = []
    if r['cmd'] == 'calls':
        result = calls
    elif r['cmd'] == 'setup.status':
        result = {'engine_installed': True, 'model_installed': True}
    elif r['cmd'] == 'queue.list':
        result = {'items': [], 'done': 0, 'pending': []}
    elif r['cmd'] == 'record.start':
        result = {'id': 'r1'}
    elif r['cmd'] == 'record.stop':
        result = {'id': 'r1', 'title': 'Recording'}
    elif r['cmd'] == 'devices.microphones':
        result = [{'name': 'USB', 'is_default': False}]
    elif r['cmd'].startswith('settings.'):
        result = {'microphone': None}
    send({'id': r['id'], 'ok': True, 'result': result})
    if r['cmd'] == 'record.start':
        send({'event': 'segment', 'id': 'r1', 'start': 0, 'end': 1, 'text': 'Hello',
              'final': False})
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

    def visible(self, name: str) -> QQuickItem | None:
        pending = [self.window.contentItem()]
        while pending:
            item = pending.pop()
            if item.objectName() == name and item.isVisible():
                return item
            pending += item.childItems()
        return None

    def click(self, name: str) -> None:
        item = self.visible(name)
        assert item is not None
        point = item.mapToScene(item.boundingRect().center())
        QTest.mouseClick(
            self.window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(int(point.x()), int(point.y())),
        )

    def calls(self) -> list[str]:
        answer: list[list[object]] = []
        self.core.call("calls", {}, lambda reply: answer.extend(reply["result"]))
        wait_until(lambda: bool(answer))
        return [str(cmd) for cmd, _ in answer]


def test_the_bar_records_and_stops_from_any_page(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: page.visible("record") is not None)
    assert page.visible("stop") is None

    page.click("record")
    wait_until(lambda: page.visible("stop") is not None)
    assert page.visible("record") is None
    wait_until(lambda: page.visible("liveText") is not None)

    page.click("stop")
    wait_until(lambda: page.visible("record") is not None)
    assert "record.start" in page.calls()
    assert "record.stop" in page.calls()
    page.core.shutdown()


def test_the_microphone_is_changed_from_the_bar(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: page.visible("microphone") is not None)
    wait_until(lambda: "devices.microphones" in page.calls())
    box = page.visible("microphone")
    assert box is not None
    QMetaObject.invokeMethod(box, "activated", Qt.ConnectionType.DirectConnection, Q_ARG(int, 1))
    wait_until(lambda: page.calls().count("settings.set") == 1)
    page.core.shutdown()
