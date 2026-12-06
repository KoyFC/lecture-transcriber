import os
import sys
import time
from collections.abc import Callable
from typing import Any, cast

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QGuiApplication

from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.models import QueueModel
from lecture_transcriber_app.queue_controller import QueueController

SCRIPT = """
import sys, json
def send(message):
    print(json.dumps(message), flush=True)
DETAILS = {'created': '2026-12-01T09:30:00', 'duration_s': 65.0,
           'subject': 's1', 'subject_name': 'Physics', 'subject_color': '#112233'}
def queue(done, *items):
    send({'event': 'queue', 'done': done, 'pending': [],
          'items': [{'id': i, 'title': i.upper(), 'state': s, **DETAILS} for i, s in items]})
for line in sys.stdin:
    r = json.loads(line)
    if r['cmd'] == 'queue.list':
        send({'id': r['id'], 'ok': True, 'result': {'done': 0, 'items': [], 'pending': []}})
    elif r['cmd'] == 'one':
        queue(0, ('a', 'running'))
    elif r['cmd'] == 'three':
        queue(0, ('a', 'running'), ('c', 'waiting'), ('b', 'waiting'))
        send({'event': 'progress', 'id': 'a', 'stage': 'final', 'done': 5, 'total': 10})
    elif r['cmd'] == 'second':
        queue(1, ('c', 'running'), ('b', 'waiting'))
    elif r['cmd'] == 'left_out':
        send({'event': 'queue', 'done': 0, 'items': [],
              'pending': [{'id': 'p', 'title': 'P', **DETAILS}]})
    elif r['cmd'] == 'empty':
        queue(0)
    elif r['cmd'] in ('queue.hold', 'queue.move', 'queue.release'):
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


def test_it_follows_the_queue_and_the_progress_of_the_running_job(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    queue = QueueController(core)
    core.start()
    wait_until(lambda: core.property("status") != "")
    assert not queue.active
    assert queue.label == "Queue empty"

    core.call("three", {}, lambda _: None)
    wait_until(lambda: queue.progress == 0.5)
    assert queue.active
    assert queue.label == "Transcribing 1 / 3"
    assert [(i["id"], i["state"], i["progress"]) for i in cast(Any, queue).items.rows()] == [
        ("a", "running", 0.5),
        ("c", "waiting", -1.0),
        ("b", "waiting", -1.0),
    ]

    core.call("second", {}, lambda _: None)
    wait_until(lambda: queue.label == "Transcribing 2 / 3")
    assert queue.progress == -1.0  # another job runs now: its length is not known yet

    core.call("left_out", {}, lambda _: None)
    wait_until(lambda: not queue.active)
    [left_out] = cast(Any, queue).pending
    assert (left_out["id"], left_out["title"]) == ("p", "P")
    assert left_out["created"] == "2026-12-01 09:30"
    assert left_out["duration"] == "0:01:05"
    assert (left_out["subjectName"], left_out["subjectColor"]) == ("Physics", "#112233")
    assert left_out["subjectId"] == "s1"
    assert queue.label == "1 to transcribe"
    core.shutdown()


def row(recording_id: str, state: str = "waiting", progress: float = -1.0) -> dict[str, Any]:
    return {
        "id": recording_id,
        "title": recording_id.upper(),
        "state": state,
        "progress": progress,
        "created": "",
        "duration": "",
        "subjectName": "",
        "subjectColor": "",
    }


def ids(model: QueueModel) -> list[str]:
    return [r["id"] for r in model.rows()]


def test_the_queue_model_changes_rows_in_place_instead_of_resetting(
    qt_app: QGuiApplication,
) -> None:
    model = QueueModel()
    resets: list[bool] = []
    moves: list[bool] = []
    model.modelReset.connect(lambda: resets.append(True))
    model.rowsMoved.connect(lambda *_: moves.append(True))

    model.update([row("a", "running"), row("b"), row("c")])
    model.update([row("a", "running"), row("c"), row("b")])  # b and c swap
    assert ids(model) == ["a", "c", "b"]
    assert moves
    model.update([row("c", "running"), row("b"), row("d")])  # a ended, d joined
    assert ids(model) == ["c", "b", "d"]
    model.set_progress("c", 0.5)
    assert model.rows()[0]["progress"] == 0.5
    assert model.runningCount == 1
    assert resets == []


def test_a_waiting_row_is_moved_among_the_waiting_ones_only(qt_app: QGuiApplication) -> None:
    model = QueueModel()
    model.update([row("a", "running"), row("b"), row("c"), row("d")])
    model.move_waiting("d", 0)
    assert ids(model) == ["a", "d", "b", "c"]
    assert model.waiting_position("c") == 2
    model.move_waiting("d", 2)
    assert ids(model) == ["a", "b", "c", "d"]
    assert model.waiting_position("a") == -1  # the running row is above the waiting ones


def test_a_dragged_card_keeps_its_place_until_it_is_dropped(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    queue = QueueController(core)
    core.start()
    wait_until(lambda: core.property("status") != "")
    core.call("three", {}, lambda _: None)
    wait_until(lambda: bool(queue.active))
    model = cast(QueueModel, queue.items)
    assert ids(model) == ["a", "c", "b"]

    queue.beginDrag()
    queue.previewMove("b", 0)
    assert ids(model) == ["a", "b", "c"]  # b is already where it will land
    core.call("second", {}, lambda _: None)  # the core says something else meanwhile
    wait_until(lambda: queue._deferred is not None)  # pyright: ignore[reportPrivateUsage]
    assert ids(model) == ["a", "b", "c"]  # ...and it waits for the drop

    queue.endDrag("b")
    wait_until(lambda: ids(model) == ["c", "b"])  # the newest state is shown once it is dropped
    core.shutdown()
