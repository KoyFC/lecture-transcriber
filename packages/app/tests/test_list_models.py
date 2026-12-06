import json
import os
import sys
import time
from collections.abc import Callable
from typing import Any, cast

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QMetaObject, QObject, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtQuickControls2 import QQuickStyle

from lecture_transcriber_app.context import context_objects
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.main import MAIN_QML
from lecture_transcriber_app.models import (
    NO_SUBJECT,
    RecordingsModel,
    RowsModel,
    SearchModel,
    TranscriptModel,
    clock,
)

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
    assert not recordings.loaded
    core.start()  # the daemon announces a status change, which reloads the list
    wait_until(lambda: recordings.rowCount() == 1)
    assert recordings.loaded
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
    transcript.open("r1", -1)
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
    "page",
    ["HomePage", "RecordingsPage", "TranscriptPage", "SettingsPage", "SubjectsPage", "QueuePage"],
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
    path = MAIN_QML.parent / "pages" / f"{page}.qml"
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)))
    item = component.create()
    QCoreApplication.processEvents()
    assert item is not None, component.errorString()
    assert warnings == []


def test_the_vocabulary_typed_in_the_settings_is_saved(qt_app: QGuiApplication) -> None:
    QQuickStyle.setStyle("Basic")
    script = (
        "import sys, json\n"
        "values = {'language': 'es+en', 'vocabulary': 'dataset'}\n"
        "for line in sys.stdin:\n"
        "    r = json.loads(line)\n"
        "    if r['cmd'] == 'settings.set':\n"
        "        values.update(r['args'])\n"
        "    result = values if r['cmd'].startswith('settings.') else []\n"
        "    if r['cmd'] == 'queue.list':\n"
        "        result = {'items': [], 'done': [], 'pending': []}\n"
        "    if r['cmd'] == 'setup.status':\n"
        "        result = {'engine_installed': True, 'model_installed': True, 'settings': values}\n"
        "    print(json.dumps({'id': r['id'], 'ok': True, 'result': result}), flush=True)\n"
    )
    core = CoreClient([sys.executable, "-c", script])
    objects = context_objects(core)
    engine = QQmlApplicationEngine()
    for name, value in objects.items():
        engine.rootContext().setContextProperty(name, value)
    component = QQmlComponent(
        engine, QUrl.fromLocalFile(str(MAIN_QML.parent / "pages" / "SettingsPage.qml"))
    )
    page = component.create()
    assert page is not None, component.errorString()
    core.start()
    settings = cast(Any, objects["settings"])
    settings.load()
    field = page.findChild(QObject, "vocabulary")
    assert field is not None
    wait_until(lambda: field.property("text") == "dataset")  # what was saved is shown

    field.setProperty("text", "overfitting, dataset")
    QMetaObject.invokeMethod(field, "editingFinished")

    wait_until(lambda: settings.values.get("vocabulary") == "overfitting, dataset")
    core.shutdown()


def test_the_subject_of_the_open_recording_can_be_changed(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    transcript = TranscriptModel(core)
    core.start()
    transcript.open("r1", -1)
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
        "    args = r['args']\n"
        "    one = args.get('subject') == 's1' or args.get('unassigned')\n"
        "    rows = [meta] if one else [meta, {**meta, 'id': 'r2'}]\n"
        "    result = rows if r['cmd'] == 'recordings.list' else None\n"
        "    print(json.dumps({'id': r['id'], 'ok': True, 'result': result}), flush=True)\n"
    )
    core = CoreClient([sys.executable, "-c", script])
    recordings = RecordingsModel(core)
    core.start()
    wait_until(lambda: recordings.rowCount() == 2)
    recordings.setFilter("s1")
    wait_until(lambda: recordings.rowCount() == 1)
    recordings.setFilter(NO_SUBJECT)
    wait_until(lambda: recordings.rowCount() == 1)
    recordings.setFilter("")
    wait_until(lambda: recordings.rowCount() == 2)
    core.shutdown()


HIT = {
    "id": "r1",
    "title": "Physics",
    "subject_color": "#112233",
    "start": 61.0,
    "end": 65.0,
    "text": "a <script> \x02Hello\x03",
}


def test_search_results_are_escaped_and_the_matches_marked(qt_app: QGuiApplication) -> None:
    script = (
        "import sys, json\n"
        f"hit = json.loads({json.dumps(HIT)!r})\n"
        "for line in sys.stdin:\n"
        "    r = json.loads(line)\n"
        "    result = [hit] if r['cmd'] == 'search' else None\n"
        "    print(json.dumps({'id': r['id'], 'ok': True, 'result': result}), flush=True)\n"
    )
    core = CoreClient([sys.executable, "-c", script])
    search = SearchModel(core)
    core.start()
    search.search("hello", "")
    wait_until(lambda: search.rowCount() == 1)
    names = roles(search)
    row = search.index(0, 0)
    assert search.data(row, names["text"]) == "a &lt;script&gt; <b>Hello</b>"
    assert search.data(row, names["time"]) == "0:01:01"
    assert search.data(row, names["color"]) == "#112233"
    search.search("  ", "")
    assert search.rowCount() == 0
    core.shutdown()


def test_an_old_search_reply_is_ignored(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    search = SearchModel(core)
    search.search("new", "")
    search._on_hits("old", {"ok": True, "result": [HIT]})  # pyright: ignore[reportPrivateUsage]
    assert search.rowCount() == 0


def test_opening_a_search_result_points_at_its_segment(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    transcript = TranscriptModel(core)
    core.start()
    transcript.open("r1", 61.0)
    wait_until(lambda: transcript.focusRow == 0)
    transcript.open("r1", 100.0)
    wait_until(lambda: transcript.focusRow == -1)
    transcript.open("r1", -1)
    wait_until(lambda: transcript.rowCount() == 1)
    assert transcript.focusRow == -1
    core.shutdown()


def test_a_transcript_is_provisional_until_its_recording_is_done(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    transcript = TranscriptModel(core)
    core.start()
    transcript._on_recording(
        {"ok": True, "result": {"meta": {**META, "status": "transcribing"}, "segments": []}}
    )
    assert transcript.status == "transcribing"

    core.eventReceived.emit({"event": "status", "id": "other", "status": "done"})
    assert transcript.status == "transcribing"  # another recording

    core.eventReceived.emit({"event": "status", "id": "r1", "status": "done"})
    wait_until(lambda: transcript.status == "done" and transcript.rowCount() == 1)
    core.shutdown()


def test_the_latest_recording_is_the_first_one_or_empty(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    recordings = RecordingsModel(core)

    def latest() -> dict[str, Any]:
        return cast(dict[str, Any], recordings.latest)

    assert latest()["id"] == ""  # nothing is known yet
    assert latest()["subjectColor"] == ""  # every key is there, so QML never reads undefined
    core.start()
    wait_until(lambda: latest()["id"] == "r1")
    assert latest()["title"] == "Physics"
    core.shutdown()


def test_a_reload_changes_the_rows_in_place_so_that_the_list_keeps_its_place(
    qt_app: QGuiApplication,
) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    recordings = RecordingsModel(core)
    resets: list[bool] = []
    changes: list[int] = []
    recordings.modelReset.connect(lambda: resets.append(True))
    recordings.dataChanged.connect(lambda top, *_: changes.append(top.row()))
    recordings._on_list({"ok": True, "result": [META, {**META, "id": "r2"}]})  # pyright: ignore[reportPrivateUsage]
    resets.clear()

    renamed = {**META, "title": "Chemistry"}
    recordings._on_list(
        {"ok": True, "result": [renamed, {**META, "id": "r2"}, {**META, "id": "r3"}]}
    )  # pyright: ignore[reportPrivateUsage]
    assert (recordings.rowCount(), changes, resets) == (3, [0], [])
    recordings._on_list({"ok": True, "result": [{**META, "id": "r3"}, renamed]})  # pyright: ignore[reportPrivateUsage]
    assert (recordings.rowCount(), resets) == (2, [])


def test_opening_a_recording_does_not_reload_the_list(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    objects = context_objects(core)
    recordings = cast(RecordingsModel, objects["recordings"])
    transcript = cast(TranscriptModel, objects["transcript"])
    core.start()
    wait_until(lambda: recordings.rowCount() == 1)
    resets: list[bool] = []
    recordings.modelReset.connect(lambda: resets.append(True))
    transcript.open("r1", -1)
    wait_until(lambda: transcript.rowCount() == 1)
    time.sleep(0.2)
    QCoreApplication.processEvents()
    assert resets == []
    core.shutdown()


def test_a_model_can_keep_only_the_finished_recordings_up_to_a_limit(
    qt_app: QGuiApplication,
) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    history = RecordingsModel(core, status="done", limit=2)
    listed = [
        {**META, "id": "r1"},
        {**META, "id": "r2", "status": "transcribing"},
        {**META, "id": "r3"},
        {**META, "id": "r4"},
    ]
    history._on_list({"ok": True, "result": listed})  # pyright: ignore[reportPrivateUsage]
    names = roles(history)
    ids = [history.data(history.index(i, 0), names["id"]) for i in range(history.rowCount())]
    assert ids == ["r1", "r3"]
