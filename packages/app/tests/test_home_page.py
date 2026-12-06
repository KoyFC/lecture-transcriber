import json
import os
import sys
import time
from collections.abc import Callable
from typing import cast

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QPoint, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from lecture_transcriber_app.context import context_objects
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.main import MAIN_QML


def meta(index: int) -> dict[str, object]:
    return {
        "id": f"r{index}",
        "title": f"Lecture {index}",
        "created": "2026-12-01T09:30:00",
        "duration_s": 60.0,
        "status": "done",
        "subject": None,
        "subject_name": None,
        "subject_color": None,
    }


SCRIPT = f"""
import sys, json
recordings = json.loads({json.dumps(json.dumps([meta(i) for i in range(7, 0, -1)]))})
calls = []
def send(message):
    print(json.dumps(message), flush=True)
for line in sys.stdin:
    r = json.loads(line)
    calls.append([r['cmd'], r['args']])
    result = {{}}
    if r['cmd'] == 'calls':
        result = calls
    elif r['cmd'] == 'recordings.list':
        result = recordings
    elif r['cmd'] == 'setup.status':
        result = {{'engine_installed': True, 'model_installed': True}}
    elif r['cmd'] in ('subjects.list', 'devices.microphones'):
        result = []
    elif r['cmd'] == 'queue.list':
        result = {{'items': [], 'done': 0, 'pending': []}}
    elif r['cmd'] == 'recording.get':
        result = {{'meta': recordings[0], 'segments': []}}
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
    def __init__(self, script: str = SCRIPT) -> None:
        QQuickStyle.setStyle("Basic")
        self.core = CoreClient([sys.executable, "-c", script])
        self.objects = context_objects(self.core)
        self.engine = QQmlApplicationEngine()
        for name, value in self.objects.items():
            self.engine.rootContext().setContextProperty(name, value)
        self.engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
        self.window = cast(QQuickWindow, self.engine.rootObjects()[0])
        self.window.show()
        self.core.start()

    def visible(self, name: str) -> list[QQuickItem]:
        found: list[QQuickItem] = []
        pending = [self.window.contentItem()]
        while pending:
            item = pending.pop()
            if item.objectName() == name and item.isVisible():
                found.append(item)
            pending += item.childItems()
        return found

    def calls(self) -> list[str]:
        answer: list[list[object]] = []
        self.core.call("calls", {}, lambda reply: answer.extend(reply["result"]))
        wait_until(lambda: bool(answer))
        return [str(call[0]) for call in answer]


def test_home_says_it_is_loading_until_the_recordings_arrive(qt_app: QGuiApplication) -> None:
    page = Window(
        SCRIPT.replace("elif r['cmd'] == 'recordings.list':", "elif r['cmd'] == 'never':")
    )
    wait_until(lambda: len(page.visible("homeLoading")) == 1)
    assert page.visible("historyRow") == []
    page.core.shutdown()


def test_home_lists_the_latest_five_transcriptions_and_opens_one(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: len(page.visible("historyRow")) == 5)
    QTest.qWait(100)
    assert len(page.visible("historyRow")) == 5  # seven finished, five shown

    row = min(page.visible("historyRow"), key=lambda r: r.mapToScene(r.position()).y())
    point = row.mapToScene(row.boundingRect().center())
    QTest.mouseClick(
        page.window,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPoint(int(point.x()), int(point.y())),
    )
    wait_until(lambda: "recording.get" in page.calls())  # the transcript page asked for it
    page.core.shutdown()
