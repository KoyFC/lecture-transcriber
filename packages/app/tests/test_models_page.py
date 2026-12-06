import os
import sys
import time
from collections.abc import Callable
from typing import Any, cast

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

# A daemon with three models: "tiny" installed and in use, "base" installed, "small" not.
SCRIPT = """
import sys, json
installed = {'tiny': True, 'base': True, 'small': False}
values = {'model': 'tiny', 'live_model': None}
calls = []
def send(message):
    print(json.dumps(message), flush=True)
for line in sys.stdin:
    r = json.loads(line)
    result = None
    if r['cmd'] == 'settings.set':
        calls.append([r['cmd'], r['args']])
        values.update(r['args'])
    if r['cmd'] in ('models.remove', 'install'):
        calls.append([r['cmd'], r['args']])
        installed[r['args'].get('name') or r['args']['model']] = r['cmd'] == 'install'
    if r['cmd'] == 'calls':
        result = calls
    if r['cmd'] in ('settings.get', 'settings.set'):
        result = values
    if r['cmd'] == 'models.list':
        result = [{'name': n, 'size': 1024 * 1024 * 50, 'installed': i,
                   'in_use': 'model' if n == 'tiny' else ''} for n, i in installed.items()]
    if r['cmd'] in ('engines.list', 'devices.microphones', 'devices.gpus'):
        result = []
    send({'id': r['id'], 'ok': True, 'result': result})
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
        QQmlExpression(context, self.window, "show('models')").evaluate()
        self.core.start()

    def named(self, name: str) -> list[QQuickItem]:
        found: list[QQuickItem] = []
        pending = [self.window.contentItem()]
        while pending:
            item = pending.pop()
            found += [item] if item.objectName() == name else []
            pending += item.childItems()
        return found

    def visible(self, name: str) -> list[QQuickItem]:
        return [item for item in self.named(name) if item.isVisible()]

    def click(self, item: QQuickItem) -> None:
        """Click the item once it has stopped moving (the rows settle as the lists arrive)."""
        place = item.mapToScene(item.boundingRect().center())
        for _ in range(50):
            QTest.qWait(50)
            moved = item.mapToScene(item.boundingRect().center())
            if moved == place:
                break
            place = moved
        point = item.mapToScene(item.boundingRect().center())
        center = QPoint(int(point.x()), int(point.y()))
        QTest.mouseClick(
            self.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center
        )

    def calls(self) -> list[list[object]]:
        """The commands the fake core has received that change models."""
        answer: list[list[object]] = []
        replied: list[bool] = []

        def received(reply: dict[str, Any]) -> None:
            answer.extend(reply["result"])
            replied.append(True)

        self.core.call("calls", {}, received)
        wait_until(lambda: bool(replied))
        return answer

    def open_delete_confirmation(self) -> None:
        """Click Delete until the confirmation shows (the first click may land while it settles)."""
        for _ in range(5):
            QTest.qWait(200)
            self.click(self.visible("delete")[0])
            QTest.qWait(300)
            if self.button_with_text("Yes") is not None:
                QTest.qWait(300)  # its animation ends
                return
        raise AssertionError("the confirmation did not open")

    def button_with_text(self, text: str) -> QQuickItem | None:
        pending = [self.window.contentItem()]
        while pending:
            item = pending.pop()
            if item.property("text") == text and item.isVisible():
                return item
            pending += item.childItems()
        return None


def test_every_model_is_listed_and_the_one_in_use_cannot_be_deleted(
    qt_app: QGuiApplication,
) -> None:
    page = Window()
    wait_until(lambda: len(page.named("modelRow")) == 3)
    assert len(page.visible("delete")) == 1  # only "base": "tiny" is in use, "small" is missing
    assert len(page.visible("download")) == 1  # only "small"
    page.core.shutdown()


def test_an_installed_model_is_chosen_from_the_page(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: len(page.visible("useLiveModel")) == 2)  # tiny and base, not small
    assert len(page.visible("useModel")) == 1  # base: tiny is the model already

    page.click(page.visible("useModel")[0])
    wait_until(
        lambda: len(page.visible("useModel")) == 1 and len(page.visible("useLiveModel")) == 2
    )
    assert ["settings.set", {"model": "base"}] in page.calls()
    page.click(max(page.visible("useLiveModel"), key=lambda b: b.mapToScene(b.position()).y()))
    wait_until(lambda: len(page.visible("useLiveModel")) == 1)
    assert any(call[0] == "settings.set" and "live_model" in call[1] for call in page.calls())  # type: ignore[index, operator]
    page.core.shutdown()


def test_deleting_asks_first_and_then_removes_the_model(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: len(page.visible("delete")) == 1)
    page.open_delete_confirmation()
    yes = page.button_with_text("Yes")
    assert yes is not None
    page.click(yes)
    wait_until(lambda: len(page.visible("delete")) == 0)
    assert ["models.remove", {"name": "base"}] in page.calls()
    page.core.shutdown()


def test_the_delete_confirmation_answers_to_the_keyboard(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: len(page.visible("delete")) == 1)
    page.open_delete_confirmation()
    QTest.keyClick(page.window, Qt.Key.Key_Escape)  # Esc cancels
    wait_until(lambda: page.button_with_text("Yes") is None)
    assert page.calls() == []

    page.open_delete_confirmation()
    QTest.keyClick(page.window, Qt.Key.Key_Return)  # Enter confirms
    wait_until(lambda: len(page.visible("delete")) == 0)
    assert ["models.remove", {"name": "base"}] in page.calls()
    page.core.shutdown()


def test_downloading_installs_the_model(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: len(page.visible("download")) == 1)
    page.click(page.visible("download")[0])
    wait_until(lambda: len(page.visible("download")) == 0)
    assert ["install", {"model": "small"}] in page.calls()
    page.core.shutdown()
