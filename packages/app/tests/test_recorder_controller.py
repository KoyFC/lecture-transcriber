import os
import sys
import time
from collections.abc import Callable

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QGuiApplication

from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.recorder_controller import RecorderController

SCRIPT = """
import sys, json
def send(message):
    print(json.dumps(message), flush=True)
def segment(recording, text):
    return {'event': 'segment', 'id': recording, 'start': 0, 'end': 2, 'text': text, 'final': False}
for line in sys.stdin:
    r = json.loads(line)
    if r['cmd'] == 'record.start' and r['args']['title'] == 'fail':
        send({'id': r['id'], 'ok': False, 'error': 'no model'})
    elif r['cmd'] == 'record.start':
        send({'id': r['id'], 'ok': True, 'result': {'id': 'r1'}})
        send({'event': 'engine', 'state': 'ready'})
        send({'event': 'level', 'db': -30})
        send({'event': 'partial', 'id': 'r1', 'text': 'Hel'})
        send({'event': 'partial', 'id': 'other', 'text': 'No'})
        send(segment('r1', ' Hello'))
        send({'event': 'partial', 'id': 'r1', 'text': 'wor'})
        send(segment('other', 'No'))
    elif r['cmd'] == 'record.stop':
        send({'event': 'status', 'id': 'r1', 'status': 'transcribing'})
        send({'id': r['id'], 'ok': True, 'result': {'id': 'r1', 'title': 'Recording'}})
        send({'event': 'progress', 'id': 'r1', 'stage': 'final', 'done': 5, 'total': 10})
    elif r['cmd'] == 'finish':
        send({'event': 'status', 'id': 'r1', 'status': 'done'})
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


def test_it_follows_a_recording_from_start_to_final_pass(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    recorder = RecorderController(core)
    core.start()
    recorder.start("Class", "")
    assert recorder.starting  # shown at once, before the daemon has answered
    recorder.start("Class", "")  # a second press while starting is ignored
    # the other recording's text is ignored; a finished phrase replaces the partial one before it
    # and the next partial phrase is shown after it
    wait_until(lambda: recorder.liveText == "Hello wor ")
    assert recorder.recording
    assert not recorder.starting
    assert recorder.startedAt != 0
    assert recorder.engineState == "ready"
    assert recorder.level == pytest.approx(0.5)
    finished: list[tuple[str, str]] = []
    recorder.finished.connect(lambda id_, title: finished.append((id_, title)))
    recorder.stop()
    assert recorder.stopping  # shown at once, before the daemon has answered
    wait_until(lambda: recorder.progress == pytest.approx(0.5))
    assert not recorder.recording
    assert not recorder.stopping
    assert recorder.startedAt == 0
    assert finished == [("r1", "Recording")]
    assert recorder.transcribing
    assert recorder.level == 0.0
    core.call("finish", {}, lambda reply: None)
    wait_until(lambda: not recorder.transcribing)
    assert recorder.progress == -1.0
    core.shutdown()


def test_a_refused_start_shows_the_reason(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    recorder = RecorderController(core)
    core.start()
    recorder.start("fail", "")
    wait_until(lambda: recorder.message == "no model")
    assert not recorder.starting
    assert recorder.startedAt == 0
    assert not recorder.recording
    core.shutdown()


def test_download_progress_has_no_recording_and_is_ignored(qt_app: QGuiApplication) -> None:
    recorder = RecorderController(CoreClient([sys.executable, "-c", SCRIPT]))
    install = {"event": "progress", "stage": "install", "item": "small", "done": 1, "total": 2}
    recorder._on_event(install)  # pyright: ignore[reportPrivateUsage]
    assert recorder.progress == -1.0
