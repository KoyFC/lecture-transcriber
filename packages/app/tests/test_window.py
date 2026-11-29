import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no display needed

import pytest
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from lecture_transcriber_app.engine_bridge import SAMPLE_ENV, EngineBridge
from lecture_transcriber_app.main import MAIN_QML


@pytest.fixture(scope="module")
def qt_app() -> QGuiApplication:
    return QGuiApplication.instance() or QGuiApplication(sys.argv)  # type: ignore[return-value]


def wait_for_status_other_than(bridge: EngineBridge, busy: str) -> None:
    deadline = time.monotonic() + 10
    while bridge.status == busy and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)


def test_main_window_loads(qt_app: QGuiApplication) -> None:
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", EngineBridge())
    engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
    assert engine.rootObjects()


def test_bridge_shows_what_the_core_process_prints(
    qt_app: QGuiApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(SAMPLE_ENV, "clip.wav")
    bridge = EngineBridge([sys.executable, "-c", "print('hello world')"])
    bridge.transcribeSample()
    assert bridge.status == "Transcribing..."
    wait_for_status_other_than(bridge, "Transcribing...")
    assert bridge.status == "hello world"


def test_bridge_asks_for_a_sample_when_none_is_set(
    qt_app: QGuiApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(SAMPLE_ENV, raising=False)
    bridge = EngineBridge()
    bridge.transcribeSample()
    assert SAMPLE_ENV in str(bridge.status)
