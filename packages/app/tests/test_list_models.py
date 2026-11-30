import json
import os
import sys
import time
from collections.abc import Callable

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle

from lecture_transcriber_app.context import context_objects
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.main import MAIN_QML
from lecture_transcriber_app.models import RecordingsModel, RowsModel, TranscriptModel, clock

META = {
    "id": "r1",
    "title": "Physics",
    "created": "2026-12-01T09:30:00",
    "duration_s": 3725.0,
    "status": "done",
    "subject": None,
    "subject_name": None,
    "subject_color": None,
}
ANSWERS = {
    "recordings.list": [META],
    "recording.get": {"meta": META, "segments": [{"start": 61.0, "end": 65.0, "text": "Hello"}]},
}
SCRIPT = (
    "import sys, json\n"
    f"answers = json.loads({json.dumps(ANSWERS)!r})\n"
    "for line in sys.stdin:\n"
    "    r = json.loads(line)\n"
    "    result = answers.get(r['cmd'])\n"
    "    print(json.dumps({'id': r['id'], 'ok': True, 'result': result}), flush=True)\n"
    "    if r['cmd'] == 'setup.status':\n"
    "        print(json.dumps({'event': 'status', 'id': 'r1', 'status': 'done'}), flush=True)\n"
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


def roles(model: RowsModel) -> dict[str, int]:
    return {bytes(name.data()).decode(): role for role, name in model.roleNames().items()}


def test_clock_formats_hours_minutes_and_seconds() -> None:
    assert clock(3725) == "1:02:05"
    assert clock(5.9) == "0:00:05"


def test_recordings_are_listed_and_reloaded_when_one_changes(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    recordings = RecordingsModel(core)
    core.start()  # the daemon announces a status change, which reloads the list
    wait_until(lambda: recordings.rowCount() == 1)
    first = recordings.index(0, 0)
    names = roles(recordings)
    assert recordings.data(first, names["title"]) == "Physics"
    assert recordings.data(first, names["subjectName"]) == ""
    assert recordings.data(first, names["subjectColor"]) == ""
    assert recordings.data(first, names["created"]) == "2026-12-01 09:30"
    assert recordings.data(first, names["duration"]) == "1:02:05"
    core.shutdown()


def test_a_transcript_shows_its_title_and_timed_segments(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    transcript = TranscriptModel(core)
    core.start()
    transcript.open("r1")
    wait_until(lambda: transcript.rowCount() == 1)
    assert transcript.title == "Physics"
    names = roles(transcript)
    assert transcript.data(transcript.index(0, 0), names["time"]) == "0:01:01"
    core.shutdown()


def test_the_window_loads_with_the_models(qt_app: QGuiApplication) -> None:
    QQuickStyle.setStyle("Basic")
    core = CoreClient([sys.executable, "-c", SCRIPT])
    objects = context_objects(core)
    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda found: warnings.extend(w.toString() for w in found))
    for name, value in objects.items():
        engine.rootContext().setContextProperty(name, value)
    engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
    assert engine.rootObjects()
    QCoreApplication.processEvents()
    assert warnings == []


@pytest.mark.parametrize(
    "page", ["RecordingsPage", "RecordingPage", "SettingsPage", "SubjectsPage"]
)
def test_every_page_loads_without_qml_warnings(qt_app: QGuiApplication, page: str) -> None:
    QQuickStyle.setStyle("Basic")
    core = CoreClient([sys.executable, "-c", SCRIPT])
    objects = context_objects(core)
    engine = QQmlApplicationEngine()
    warnings: list[str] = []
    engine.warnings.connect(lambda found: warnings.extend(w.toString() for w in found))
    for name, value in objects.items():
        engine.rootContext().setContextProperty(name, value)
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(MAIN_QML.with_name(f"{page}.qml"))))
    item = component.create()
    QCoreApplication.processEvents()
    assert item is not None, component.errorString()
    assert warnings == []


def test_the_subject_of_the_open_recording_can_be_changed(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    transcript = TranscriptModel(core)
    core.start()
    transcript.open("r1")
    wait_until(lambda: transcript.recordingId == "r1")
    assert transcript.subject == ""
    transcript.setSubject("s1")
    wait_until(lambda: transcript.subject == "s1")
    core.shutdown()


def test_the_list_can_be_limited_to_one_subject(qt_app: QGuiApplication) -> None:
    script = (
        "import sys, json\n"
        f"meta = json.loads({json.dumps(META)!r})\n"
        "for line in sys.stdin:\n"
        "    r = json.loads(line)\n"
        "    rows = [meta] if r['args'].get('subject') == 's1' else [meta, meta]\n"
        "    result = rows if r['cmd'] == 'recordings.list' else None\n"
        "    print(json.dumps({'id': r['id'], 'ok': True, 'result': result}), flush=True)\n"
    )
    core = CoreClient([sys.executable, "-c", script])
    recordings = RecordingsModel(core)
    core.start()
    wait_until(lambda: recordings.rowCount() == 2)
    recordings.setFilter("s1")
    wait_until(lambda: recordings.rowCount() == 1)
    recordings.setFilter("")
    wait_until(lambda: recordings.rowCount() == 2)
    core.shutdown()
