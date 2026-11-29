import os
import sys
import time
from collections.abc import Callable
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no display needed

import pytest
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.main import MAIN_QML

ECHO = "import sys, json\n" + (
    "for line in sys.stdin:\n"
    "    r = json.loads(line)\n"
    "    print(json.dumps({'event': 'hello'}), flush=True)\n"
    "    print(json.dumps({'id': r['id'], 'ok': True, 'result': r['cmd']}), flush=True)\n"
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


def test_main_window_loads(qt_app: QGuiApplication) -> None:
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("core", CoreClient([sys.executable, "-c", ""]))
    engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
    assert engine.rootObjects()


def test_replies_and_events_reach_the_caller(qt_app: QGuiApplication) -> None:
    client = CoreClient([sys.executable, "-c", ECHO])
    events: list[dict[str, Any]] = []
    replies: list[dict[str, Any]] = []
    client.eventReceived.connect(events.append)
    client.start()
    wait_until(lambda: client.status == "Core ready")
    client.call("ping", {}, replies.append)
    wait_until(lambda: bool(replies))
    assert replies == [{"id": 2, "ok": True, "result": "ping"}]
    assert events[-1] == {"event": "hello"}
    client.shutdown()


def test_a_core_that_dies_fails_the_waiting_requests_and_is_restarted(
    qt_app: QGuiApplication, tmp_path: Any
) -> None:
    marker = tmp_path / "started"
    script = (
        f"import os, sys\nopen({str(marker)!r}, 'a').write('x')\n"
        "sys.stdin.readline()\nos._exit(1)\n"
    )
    client = CoreClient([sys.executable, "-c", script])
    replies: list[dict[str, Any]] = []
    client.start()
    client.call("ping", {}, replies.append)
    wait_until(lambda: marker.exists() and marker.read_text() == "xx")
    assert all(reply["ok"] is False for reply in replies)
    assert replies
    client.shutdown()


def test_a_missing_core_is_reported(qt_app: QGuiApplication) -> None:
    client = CoreClient(["no-such-program-lecture-transcriber"])
    client.start()
    wait_until(lambda: str(client.status).startswith("Could not start"))
