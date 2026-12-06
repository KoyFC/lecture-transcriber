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

SCRIPT = """
import sys, json
def send(message):
    print(json.dumps(message), flush=True)
waiting = ['c', 'b']
calls = []
DETAILS = {'created': None, 'duration_s': None, 'subject_name': None, 'subject_color': None}
def queue():
    items = [{'id': 'a', 'title': 'A', 'state': 'running', **DETAILS}]
    items += [{'id': i, 'title': i.upper(), 'state': 'waiting', **DETAILS} for i in waiting]
    send({'event': 'queue', 'done': 0, 'items': items,
          'pending': [{'id': 'p', 'title': 'P', **DETAILS}]})
for line in sys.stdin:
    r = json.loads(line)
    calls.append(r['cmd'])
    if r['cmd'] == 'show':
        queue()
    elif r['cmd'] == 'calls':
        send({'id': r['id'], 'ok': True, 'result': calls})
        continue
    elif r['cmd'] == 'queue.move':
        waiting.remove(r['args']['id'])
        waiting.insert(r['args']['position'], r['args']['id'])
        queue()
    elif r['cmd'] == 'queue.remove':
        waiting.remove(r['args']['id'])
        queue()
    if r['cmd'].startswith('queue.') or r['cmd'] == 'show':
        send({'id': r['id'], 'ok': True, 'result': None})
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
        context = self.engine.contextForObject(self.window)
        QQmlExpression(context, self.window, "show('queue')").evaluate()
        self.core.start()
        self.core.call("show", {}, lambda _: None)

    def order(self) -> list[str]:
        queue = cast(Any, self.objects["queue"])
        return [item["id"] for item in queue.items.rows()]

    def calls(self) -> list[str]:
        """The commands the fake core has received, from the first ``show``."""
        answer: list[str] = []
        self.core.call("calls", {}, lambda reply: answer.extend(reply["result"]))
        wait_until(lambda: bool(answer))
        return [cmd for cmd in answer if cmd != "calls"][answer.index("show") :]

    def named(self, name: str) -> list[QQuickItem]:
        found: list[QQuickItem] = []
        pending = [self.window.contentItem()]
        while pending:
            item = pending.pop()
            found += [item] if item.objectName() == name else []
            pending += item.childItems()
        return found

    def center(self, item: QQuickItem) -> QPoint:
        point = item.mapToScene(item.boundingRect().center())
        return QPoint(int(point.x()), int(point.y()))


def test_a_waiting_recording_is_dragged_to_a_new_place(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: len(page.named("card")) == 3)
    cards = sorted(page.named("card"), key=lambda c: c.mapToScene(c.position()).y())
    last = cards[2]
    start = page.center(last) - QPoint(int(last.width() // 2) - 20, 0)  # on the title, not a button
    end = page.center(cards[1]) - QPoint(int(last.width() // 2) - 20, 0) - QPoint(0, 8)

    QTest.mousePress(page.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    for step in range(1, 11):
        point = QPoint(
            start.x() + (end.x() - start.x()) * step // 10,
            start.y() + (end.y() - start.y()) * step // 10,
        )
        QTest.mouseMove(page.window, point)
        QCoreApplication.processEvents()

    # Still dragging: the gap is already where the card would land, the core knows nothing yet
    # but that the queue is held, and the card in the gap and the ghost are told apart.
    assert page.order() == ["a", "b", "c"]
    assert page.named("ghost")[0].isVisible()
    assert page.calls() == ["show", "queue.hold"]

    QTest.mouseRelease(page.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
    wait_until(lambda: page.calls()[-1] == "queue.release")
    assert page.calls()[1:] == ["queue.hold", "queue.move", "queue.release"]  # one move, on drop
    assert not page.named("ghost")[0].isVisible()
    assert page.order() == ["a", "b", "c"]
    page.core.shutdown()


def test_a_right_click_on_a_queue_card_or_a_left_out_row_opens_the_recording_menu(
    qt_app: QGuiApplication,
) -> None:
    page = Window()
    wait_until(lambda: len(page.named("card")) == 3 and len(page.named("pendingRow")) == 1)

    def menu_is_open() -> bool:  # the Home page that was replaced may still be there, closed
        menus = page.window.findChildren(QObject, "recordingMenu")
        return any(bool(menu.property("visible")) for menu in menus)

    for item in (page.named("card")[0], page.named("pendingRow")[0]):
        QTest.mouseClick(
            page.window,
            Qt.MouseButton.RightButton,
            Qt.KeyboardModifier.NoModifier,
            page.center(item) - QPoint(int(item.width() // 2) - 20, 0),  # not on a button
        )
        wait_until(menu_is_open)
        QTest.keyClick(page.window, Qt.Key.Key_Escape)
        wait_until(lambda: not menu_is_open())
    page.core.shutdown()


def test_the_buttons_move_and_remove_a_waiting_recording(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: len(page.named("card")) == 3)

    for name, order in (("up", ["a", "b", "c"]), ("remove", ["a", "b"])):
        buttons = [b for b in page.named(name) if b.isVisible() and b.isEnabled()]
        button = max(buttons, key=lambda b: page.center(b).y())
        QTest.mouseClick(
            page.window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            page.center(button),
        )
        wait_until(lambda order=order: page.order() == order)
        QTest.qWait(100)  # the rows move to their new places on the next frames
    page.core.shutdown()
