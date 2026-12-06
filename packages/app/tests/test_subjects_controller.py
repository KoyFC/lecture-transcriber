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
from lecture_transcriber_app.subjects_controller import SubjectsController

# A daemon that keeps subjects in memory and refuses a second subject with the same name.
SCRIPT = """
import sys, json
subjects = []
def send(message):
    print(json.dumps(message), flush=True)
for line in sys.stdin:
    r = json.loads(line)
    a = r['args']
    if r['cmd'] == 'subjects.create':
        if any(s['name'] == a['name'] for s in subjects):
            send({'id': r['id'], 'ok': False, 'error': 'already there'})
            continue
        subjects.append({'id': 's%d' % len(subjects), 'name': a['name'], 'color': '#000000'})
    if r['cmd'] == 'subjects.update':
        [s for s in subjects if s['id'] == a['id']][0].update(
            {k: v for k, v in a.items() if k != 'id'})
    if r['cmd'] == 'subjects.delete':
        subjects = [s for s in subjects if s['id'] != a['id']]
    send({'id': r['id'], 'ok': True, 'result': subjects if r['cmd'] == 'subjects.list' else None})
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


def items(subjects: SubjectsController) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], subjects.items)


def test_subjects_are_created_recolored_and_removed(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    subjects = SubjectsController(core)
    core.start()
    subjects.create("Maths")
    wait_until(lambda: len(items(subjects)) == 1)
    assert items(subjects)[0]["color"] == "#000000"
    subjects.setColor("s0", "")
    wait_until(lambda: items(subjects)[0]["color"] == "")
    subjects.rename("s0", "Algebra")
    wait_until(lambda: items(subjects)[0]["name"] == "Algebra")
    subjects.setVocabulary("s0", "overfitting, dataset")
    wait_until(lambda: items(subjects)[0].get("vocabulary") == "overfitting, dataset")
    subjects.remove("s0")
    wait_until(lambda: items(subjects) == [])
    core.shutdown()


def test_an_error_is_shown_as_a_message(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    subjects = SubjectsController(core)
    core.start()
    subjects.create("Maths")
    subjects.create("Maths")
    wait_until(lambda: subjects.message == "already there" and len(items(subjects)) == 1)
    core.shutdown()
