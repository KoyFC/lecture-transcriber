import os
import sys
import time
from collections.abc import Callable
from typing import cast

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QPoint, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlExpression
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
for line in sys.stdin:
    r = json.loads(line)
    result = []
    if r['cmd'] == 'setup.status':
        result = {'engine_installed': True, 'model_installed': True}
    elif r['cmd'] == 'queue.list':
        result = {'items': [], 'done': 0, 'pending': []}
    elif r['cmd'] == 'record.start':
        result = {'id': 'r1'}
    elif r['cmd'] == 'devices.microphones':
        result = [{'name': 'USB', 'is_default': False}]
    elif r['cmd'].startswith('settings.'):
        result = {'microphone': None}
    send({'id': r['id'], 'ok': True, 'result': result})
    if r['cmd'] == 'record.start':
        send({'event': 'segment', 'id': 'r1', 'start': 0, 'end': 1, 'text': 'Hello there',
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

    def show(self, section: str) -> None:
        context = self.engine.contextForObject(self.window)
        QQmlExpression(context, self.window, f"show('{section}')").evaluate()
        QTest.qWait(50)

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


def test_the_live_page_shows_the_text_and_the_bar_leaves_it_out(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: page.visible("record") is not None)
    page.show("live")
    assert page.visible("notRecording") is not None
    assert page.visible("liveTranscript") is None

    page.click("record")
    wait_until(lambda: page.visible("liveTranscript") is not None)
    assert page.visible("notRecording") is None
    assert page.visible("liveLevel") is not None
    wait_until(lambda: "Hello there" in str(page.visible("liveTranscript").property("text")))  # type: ignore[union-attr]
    assert page.visible("liveText") is None  # the bar's last words are on the page instead
    assert page.visible("stop") is not None  # but Stop stays in the bar

    page.show("home")
    wait_until(lambda: page.visible("liveText") is not None)
    wait_until(lambda: page.visible("liveTranscript") is None)  # the old page goes away
    page.click("stop")
    page.core.shutdown()
