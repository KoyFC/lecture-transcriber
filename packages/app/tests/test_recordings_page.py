import json
import os
import sys
import time
from collections.abc import Callable
from typing import Any, cast

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QObject, QPoint, Qt, QUrl
from PySide6.QtGui import QGuiApplication, QInputDevice, QPointingDevice, QWheelEvent
from PySide6.QtQml import QQmlApplicationEngine, QQmlExpression
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from lecture_transcriber_app.context import context_objects
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.main import MAIN_QML
from lecture_transcriber_app.models import RecordingsModel

STEP = 132  # pixels a notch of the wheel scrolls, as in WheelScroll.qml
TOUCHPAD_FACTOR = 2.5  # times the fingers' movement, "Normal" in Theme.qml
SUBJECTS = [{"id": "s1", "name": "Physics", "color": "#3b82f6"}]


def meta(index: int) -> dict[str, Any]:
    in_physics = index % 2 == 0
    return {
        "id": f"r{index:02}",
        "title": f"Lecture {index}",
        "created": "2026-12-01T09:30:00",
        "duration_s": 60.0,
        "status": "done",
        "subject": "s1" if in_physics else None,
        "subject_name": "Physics" if in_physics else None,
        "subject_color": "#3b82f6" if in_physics else None,
    }


SCRIPT = (
    "import sys, json\n"
    f"subjects = json.loads({json.dumps(SUBJECTS)!r})\n"
    f"recordings = json.loads({json.dumps([meta(i) for i in range(40, 0, -1)])!r})\n"
    "def send(message):\n"
    "    print(json.dumps(message), flush=True)\n"
    "for line in sys.stdin:\n"
    "    r = json.loads(line)\n"
    "    args = r.get('args', {})\n"
    "    result = {} if r['cmd'].startswith('settings.') else []\n"
    "    if r['cmd'] == 'settings.set':\n"
    "        result = args\n"
    "    if r['cmd'] == 'subjects.list':\n"
    "        result = subjects\n"
    "    elif r['cmd'] == 'recordings.list':\n"
    "        wanted = args.get('subject')\n"
    "        result = [m for m in recordings if not wanted or m['subject'] == wanted]\n"
    "    elif r['cmd'] == 'recording.get':\n"
    "        result = {'meta': recordings[0], 'segments': []}\n"
    "    send({'id': r['id'], 'ok': True, 'result': result})\n"
    "    if r['cmd'] == 'recording.get':\n"
    "        send({'event': 'status', 'id': 'r40', 'status': 'done'})\n"
)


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
        self.context = self.engine.contextForObject(self.window)
        self.run("show('recordings')")
        self.core.start()
        cast(Any, self.objects["subjects"]).refresh()
        self.recordings.refresh()

    @property
    def recordings(self) -> RecordingsModel:
        return cast(RecordingsModel, self.objects["recordings"])

    def run(self, code: str) -> Any:
        return QQmlExpression(self.context, self.window, code).evaluate()

    def named(self, name: str) -> QQuickItem:
        pending = [self.window.contentItem()]
        while pending:
            item = pending.pop()
            if item.objectName() == name:
                return item
            pending += item.childItems()
        raise AssertionError(f"no item named {name}")

    def click(self, name: str) -> None:
        item = self.named(name)
        point = item.mapToScene(item.boundingRect().center())
        QTest.mouseClick(
            self.window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(int(point.x()), int(point.y())),
        )


def test_the_list_keeps_its_scroll_when_a_recording_is_opened_and_closed(
    qt_app: QGuiApplication,
) -> None:
    page = Window()
    wait_until(lambda: page.recordings.rowCount() == 40)
    lst = page.named("recordingsList")
    lst.setProperty("contentY", 600)
    QTest.qWait(50)
    assert lst.property("contentY") == 600

    page.run("openRecording('r40', -1)")  # opens the transcript, which reports a status change
    QTest.qWait(300)
    page.run("stack.pop()")
    QTest.qWait(100)
    assert page.recordings.rowCount() == 40
    assert lst.property("contentY") == 600
    page.core.shutdown()


def turn_wheel(
    page: Window,
    view: QQuickItem,
    angle: int,
    pixels: int,
    phase: Qt.ScrollPhase = Qt.ScrollPhase.NoScrollPhase,
) -> None:
    """Send a wheel event as Qt on Wayland does: from a touchpad, whatever the device."""
    touchpad = QPointingDevice(
        "touchpad",
        1,
        QInputDevice.DeviceType.TouchPad,
        QPointingDevice.PointerType.Finger,
        QInputDevice.Capability.Position
        | QInputDevice.Capability.Scroll
        | QInputDevice.Capability.PixelScroll,
        1,
        3,
    )
    center = view.mapToScene(view.boundingRect().center())
    event = QWheelEvent(
        center,
        center,
        QPoint(0, pixels),
        QPoint(0, angle),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        phase,
        False,
        Qt.MouseEventSource.MouseEventNotSynthesized,
        touchpad,
    )
    QCoreApplication.sendEvent(page.window, event)


def notches(page: Window, view: QQuickItem, clicks: int) -> None:
    turn_wheel(page, view, 120 * clicks, 15 * clicks)  # the system sends the pixels of a notch too
    QTest.qWait(400)  # the view glides to its place


def test_the_wheel_scrolls_a_whole_step_per_notch(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: page.recordings.rowCount() == 40)
    QTest.qWait(200)  # the window is laid out
    lst = page.named("recordingsList")

    start = lst.property("contentY")
    notches(page, lst, -1)
    assert lst.property("contentY") == start + STEP
    notches(page, lst, -2)
    assert lst.property("contentY") == start + 3 * STEP
    notches(page, lst, 5)
    assert lst.property("contentY") == start  # not above the top
    page.core.shutdown()


def test_a_high_resolution_wheel_scrolls_in_proportion(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: page.recordings.rowCount() == 40)
    QTest.qWait(200)
    lst = page.named("recordingsList")

    start = lst.property("contentY")
    for _ in range(4):  # four quarters of a notch, with the pixels rounded as the system does
        turn_wheel(page, lst, -30, -4)
        QTest.qWait(16)
    QTest.qWait(400)
    assert lst.property("contentY") == pytest.approx(start + STEP)
    page.core.shutdown()


def test_the_touchpad_moves_the_view_with_the_fingers_and_coasts(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: page.recordings.rowCount() == 40)
    QTest.qWait(200)
    lst = page.named("recordingsList")

    start = lst.property("contentY")
    turn_wheel(page, lst, 0, 0, Qt.ScrollPhase.ScrollBegin)
    for _ in range(6):
        turn_wheel(page, lst, -80, -10, Qt.ScrollPhase.ScrollUpdate)
        QTest.qWait(16)
    moved = 60 * TOUCHPAD_FACTOR
    assert lst.property("contentY") == start + moved  # farther than the fingers moved
    turn_wheel(page, lst, 0, 0, Qt.ScrollPhase.ScrollEnd)
    QTest.qWait(600)
    assert lst.property("contentY") > start + moved  # it coasts on after the fingers lift
    page.core.shutdown()


def test_a_touchpad_that_sends_only_pixels_glides_as_far_as_the_fingers_times_the_speed(
    qt_app: QGuiApplication,
) -> None:
    page = Window()
    wait_until(lambda: page.recordings.rowCount() == 40)
    QTest.qWait(200)
    lst = page.named("recordingsList")

    start = lst.property("contentY")
    turn_wheel(page, lst, 0, -20)  # no phase and no angle
    QTest.qWait(400)
    assert lst.property("contentY") == pytest.approx(start + 20 * TOUCHPAD_FACTOR)
    page.core.shutdown()


def test_the_touchpad_speed_is_a_setting(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: page.recordings.rowCount() == 40)
    QTest.qWait(200)
    lst = page.named("recordingsList")

    cast(Any, page.objects["settings"]).choose("scroll_speed", "very_fast")
    QTest.qWait(200)  # the daemon answers and the window binds the speed
    start = lst.property("contentY")
    turn_wheel(page, lst, 0, 0, Qt.ScrollPhase.ScrollBegin)
    turn_wheel(page, lst, -80, -10, Qt.ScrollPhase.ScrollUpdate)
    assert lst.property("contentY") == start + 10 * 6
    page.core.shutdown()


def test_the_wheel_scrolls_the_settings_a_whole_step_per_notch(qt_app: QGuiApplication) -> None:
    page = Window()
    page.run("show('settings')")
    QTest.qWait(300)
    scroll = page.named("settingsScroll")

    start = scroll.property("contentY")  # the top margin is above zero
    notches(page, scroll, -1)
    assert scroll.property("contentY") == start + STEP
    page.core.shutdown()


def test_a_model_download_shows_in_its_row(qt_app: QGuiApplication) -> None:
    page = Window()
    page.run("show('settings')")
    QTest.qWait(300)
    download = page.named("modelDownload")
    assert not download.isVisible()

    settings = cast(Any, page.objects["settings"])
    settings._start_download("medium", "model")  # pyright: ignore[reportPrivateUsage]
    QTest.qWait(50)
    assert download.isVisible()
    page.core.shutdown()


def test_the_recordings_are_shown_as_a_list_or_a_grid(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: page.recordings.rowCount() == 40)
    assert page.named("recordingsList").isVisible()
    assert not page.named("recordingsGrid").isVisible()

    page.click("gridView")
    wait_until(lambda: page.named("recordingsGrid").isVisible())
    assert not page.named("recordingsList").isVisible()

    page.click("listView")
    wait_until(lambda: page.named("recordingsList").isVisible())
    page.core.shutdown()


def test_a_subject_opens_as_a_folder_and_the_title_leads_back(qt_app: QGuiApplication) -> None:
    page = Window()
    wait_until(lambda: page.recordings.rowCount() == 40)
    assert not page.named("allRecordings").isVisible()  # no folder is open

    page.run("stack.currentItem.openFolder('s1')")
    wait_until(lambda: page.recordings.rowCount() == 20)
    assert page.named("allRecordings").isVisible()

    page.click("allRecordings")
    wait_until(lambda: page.recordings.rowCount() == 40)
    assert not page.named("allRecordings").isVisible()
    page.core.shutdown()


def test_a_right_click_on_the_latest_recording_of_home_opens_its_menu(
    qt_app: QGuiApplication,
) -> None:
    page = Window()
    page.run("show('home')")
    wait_until(lambda: page.named("latestRecording").isVisible())
    QTest.qWait(300)  # the window is laid out
    item = page.named("latestRecording")
    point = item.mapToScene(item.boundingRect().center())
    QTest.mouseClick(
        page.window,
        Qt.MouseButton.RightButton,
        Qt.KeyboardModifier.NoModifier,
        QPoint(int(point.x()), int(point.y())),
    )
    menu = page.window.findChild(QObject, "recordingMenu")
    assert menu is not None
    wait_until(lambda: bool(menu.property("visible")))
    page.core.shutdown()
