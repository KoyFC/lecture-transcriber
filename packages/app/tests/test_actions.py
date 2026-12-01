import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication

from lecture_transcriber_app.actions import Actions
from lecture_transcriber_app.core_client import CoreClient

# Writes each request it gets to the file named by its first argument and refuses imports.
SCRIPT = """
import sys, json
for line in sys.stdin:
    r = json.loads(line)
    open(sys.argv[1], 'a').write(line)
    if r['cmd'] == 'import':
        print(json.dumps({'id': r['id'], 'ok': False, 'error': 'not installed'}), flush=True)
    else:
        print(json.dumps({'id': r['id'], 'ok': True, 'result': None}), flush=True)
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


def test_export_sends_the_format_of_the_file_name(qt_app: QGuiApplication, tmp_path: Path) -> None:
    requests = tmp_path / "requests"
    core = CoreClient([sys.executable, "-c", SCRIPT, str(requests)])
    actions = Actions(core)
    core.start()
    actions.exportTranscript("r1", QUrl.fromLocalFile(str(tmp_path / "notes.SRT")))
    wait_until(lambda: requests.exists() and requests.read_text().count("\n") == 2)
    sent = json.loads(requests.read_text().splitlines()[1])
    # Qt gives paths with forward slashes, also on Windows.
    assert Path(sent["args"].pop("path")) == tmp_path / "notes.SRT"
    assert sent["args"] == {"id": "r1", "format": "srt"}
    core.shutdown()


def test_import_sends_the_subject_only_when_there_is_one(
    qt_app: QGuiApplication, tmp_path: Path
) -> None:
    requests = tmp_path / "requests"
    core = CoreClient([sys.executable, "-c", SCRIPT, str(requests)])
    actions = Actions(core)
    core.start()
    actions.importFile(QUrl.fromLocalFile(str(tmp_path / "a.wav")), "")
    actions.importFile(QUrl.fromLocalFile(str(tmp_path / "b.wav")), "s1")
    wait_until(lambda: requests.exists() and requests.read_text().count("\n") == 3)
    sent = [json.loads(line)["args"] for line in requests.read_text().splitlines()[1:]]
    assert "subject" not in sent[0]
    assert sent[1]["subject"] == "s1"
    core.shutdown()


def test_an_unknown_extension_is_not_sent(qt_app: QGuiApplication, tmp_path: Path) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT, str(tmp_path / "requests")])
    actions = Actions(core)
    actions.exportTranscript("r1", QUrl.fromLocalFile(str(tmp_path / "notes.doc")))
    assert "txt, md, srt" in str(actions.message)


def test_a_refused_import_shows_the_reason(qt_app: QGuiApplication, tmp_path: Path) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT, str(tmp_path / "requests")])
    actions = Actions(core)
    core.start()
    actions.importFile(QUrl.fromLocalFile(str(tmp_path / "lecture.mp3")), "")
    wait_until(lambda: actions.message == "not installed")
    core.shutdown()


def test_editing_a_recording_sends_the_command_and_tells_the_lists_to_reload(
    qt_app: QGuiApplication, tmp_path: Path
) -> None:
    requests = tmp_path / "requests"
    core = CoreClient([sys.executable, "-c", SCRIPT, str(requests)])
    actions = Actions(core)
    changed: list[bool] = []
    actions.recordingsChanged.connect(lambda: changed.append(True))
    core.start()
    actions.renameRecording("r1", "Physics")
    actions.setRecordingSubject("r1", "")
    actions.deleteRecording("r1")
    wait_until(lambda: len(changed) == 3)
    sent = [json.loads(line) for line in requests.read_text().splitlines()[1:]]
    assert [(r["cmd"], r["args"]) for r in sent] == [
        ("recording.rename", {"id": "r1", "title": "Physics"}),
        ("recording.set_subject", {"id": "r1", "subject": None}),
        ("recording.delete", {"id": "r1"}),
    ]
    core.shutdown()


def test_the_folders_are_opened_in_the_file_manager(
    qt_app: QGuiApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LECTURE_TRANSCRIBER_DATA_DIR", str(tmp_path))
    opened: list[str] = []
    monkeypatch.setattr(
        "lecture_transcriber_app.actions.QDesktopServices.openUrl",
        lambda url: opened.append(url.toLocalFile()) or True,
    )
    actions = Actions(CoreClient())
    actions.openRecordingsFolder()  # made if it does not exist yet
    (tmp_path / "recordings" / "r1").mkdir()
    actions.openRecordingFolder("r1")
    assert opened == [str(tmp_path / "recordings"), str(tmp_path / "recordings" / "r1")]

    actions.openRecordingFolder("gone")
    assert actions.message == "This recording has no folder"
    assert len(opened) == 2
