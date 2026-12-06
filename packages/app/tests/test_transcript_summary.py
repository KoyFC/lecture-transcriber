import os
import sys
import time
from collections.abc import Callable
from typing import Any, cast

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication, QMetaObject, QObject, QPoint, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlExpression
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from lecture_transcriber_app.context import context_objects
from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.main import MAIN_QML
from lecture_transcriber_app.models import TranscriptModel

# A daemon with one finished recording. The provider chosen decides how a summary goes:
# "anthropic" works, "gemini" fails, and nothing happens without a provider.
SCRIPT = """
import sys, json
values = {'summary_provider': 'none', 'summary_consent': [], 'summary_model': ''}
summary = {'text': None}
def send(message):
    print(json.dumps(message), flush=True)
for line in sys.stdin:
    r = json.loads(line)
    cmd = r['cmd']
    reply = {'id': r['id'], 'ok': True, 'result': None}
    if cmd in ('settings.get', 'settings.set'):
        if cmd == 'settings.set':
            values.update(r['args'])
        reply['result'] = values
    elif cmd == 'recording.get':
        reply['result'] = {
            'meta': {'id': 'r1', 'title': 'Lecture', 'status': 'done', 'subject': None},
            'segments': [{'start': 0.0, 'end': 1.0, 'text': 'Hello'}],
            'summary': summary['text'],
        }
    elif cmd == 'summary.generate':
        provider = values['summary_provider']
        send({'event': 'summary', 'id': 'r1', 'status': 'generating'})
        if provider == 'gemini':
            error = 'Gemini rejected the API key'
            send({'event': 'summary', 'id': 'r1', 'status': 'failed', 'error': error})
            reply = {'id': r['id'], 'ok': False, 'error': error}
        elif provider == 'anthropic':
            summary['text'] = '# Summary\\n\\nThe lecture was about **physics**.'
            send({'event': 'summary', 'id': 'r1', 'status': 'done'})
        else:
            reply = {'id': r['id'], 'ok': False, 'error': 'Choose an AI provider in Settings'}
    elif cmd == 'summary.status':
        reply['result'] = {}
    elif cmd == 'chatgpt.account':
        reply['result'] = {'email': None}
    elif cmd == 'setup.status':
        reply['result'] = {'engine_installed': True, 'model_installed': True}
    elif cmd == 'queue.list':
        reply['result'] = {'items': [], 'done': 0, 'pending': []}
    elif cmd.endswith('.list') or cmd in ('devices.microphones', 'devices.gpus'):
        reply['result'] = []
    send(reply)
"""


@pytest.fixture(scope="module")
def qt_app() -> QGuiApplication:
    QQuickStyle.setStyle("Basic")
    return QGuiApplication.instance() or QGuiApplication(sys.argv)  # type: ignore[return-value]


def wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 10
    while not condition() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert condition()


def test_a_summary_is_requested_and_arrives_through_the_events(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    transcript = TranscriptModel(core)
    core.start()
    core.call("settings.set", {"summary_provider": "anthropic"}, lambda _: None)
    transcript.open("r1", -1)
    wait_until(lambda: transcript.recordingId == "r1")
    assert (transcript.summary, transcript.summarizing, transcript.summaryError) == ("", False, "")

    transcript.summarize()
    wait_until(lambda: "physics" in str(transcript.summary))
    assert (transcript.summarizing, transcript.summaryError) == (False, "")
    core.shutdown()


def test_a_failed_summary_says_why_and_can_be_retried(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    transcript = TranscriptModel(core)
    core.start()
    core.call("settings.set", {"summary_provider": "gemini"}, lambda _: None)
    transcript.open("r1", -1)
    wait_until(lambda: transcript.recordingId == "r1")

    transcript.summarize()
    wait_until(lambda: transcript.summaryError == "Gemini rejected the API key")
    assert (transcript.summarizing, transcript.summary) == (False, "")
    core.shutdown()


def test_what_the_core_refuses_before_starting_is_shown_too(qt_app: QGuiApplication) -> None:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    transcript = TranscriptModel(core)
    core.start()
    transcript.open("r1", -1)
    wait_until(lambda: transcript.recordingId == "r1")
    transcript.summarize()
    wait_until(lambda: transcript.summaryError == "Choose an AI provider in Settings")
    core.shutdown()


class Window:
    def __init__(self) -> None:
        self.kept: list[QQuickItem] = []
        self.core = CoreClient([sys.executable, "-c", SCRIPT])
        self.objects = context_objects(self.core)
        self.engine = QQmlApplicationEngine()
        for name, value in self.objects.items():
            self.engine.rootContext().setContextProperty(name, value)
        self.engine.load(QUrl.fromLocalFile(str(MAIN_QML)))
        self.window = cast(QQuickWindow, self.engine.rootObjects()[0])
        self.window.show()
        self.context = self.engine.contextForObject(self.window)
        self.core.start()
        self.settings.load()
        self.run("openRecording('r1', -1)")
        wait_until(lambda: cast(TranscriptModel, self.objects["transcript"]).recordingId == "r1")
        QTest.qWait(300)  # the page slides in

    @property
    def settings(self) -> Any:
        return self.objects["settings"]

    @property
    def transcript(self) -> TranscriptModel:
        return cast(TranscriptModel, self.objects["transcript"])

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

    def dialog(self, name: str) -> QObject:
        """A dialog is not an item: look for it among the objects each ancestor owns."""
        item: QQuickItem | None = self.named("summarizeButton")
        while item is not None:
            self.kept.append(item)  # the wrapper of a parent must outlive what it found
            found = item.findChild(QObject, name)
            if found is not None:
                return found
            item = item.parentItem()
        raise AssertionError(f"no dialog named {name}")

    def click(self, name: str) -> None:
        item = self.named(name)
        point = item.mapToScene(item.boundingRect().center())
        center = QPoint(int(point.x()), int(point.y()))
        QTest.mouseMove(self.window, center)  # a fresh window ignores a click it never hovered
        QTest.qWait(100)
        QTest.mouseClick(
            self.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center
        )
        QTest.qWait(100)


def test_summarize_needs_a_provider_and_the_page_says_so(qt_app: QGuiApplication) -> None:
    page = Window()
    assert page.named("summarizeButton").property("enabled") is False
    assert page.named("summaryHint").property("visible") is True
    assert page.named("summaryTabs").property("visible") is False
    page.core.shutdown()


def test_the_first_summary_asks_for_consent_and_then_shows_the_summary(
    qt_app: QGuiApplication,
) -> None:
    page = Window()
    page.settings.choose("summary_provider", "anthropic")
    wait_until(lambda: page.named("summarizeButton").property("enabled") is True)
    assert page.named("summaryHint").property("visible") is False

    page.click("summarizeButton")
    dialog = page.dialog("consentDialog")
    wait_until(lambda: dialog.property("visible") is True)
    assert "Claude" in str(dialog.property("title"))
    assert "not the audio" in str(dialog.property("message"))

    QMetaObject.invokeMethod(dialog, "accept")
    wait_until(lambda: "physics" in str(page.named("summaryText").property("text")))
    assert page.settings.values["summary_consent"] == ["anthropic"]
    assert page.named("summaryTabs").property("visible") is True
    assert page.named("summarizeButton").property("text") == "Summarize again"

    page.click("summarizeButton")  # consent was given: no dialog this time
    assert dialog.property("visible") is False
    page.core.shutdown()


def test_a_failure_is_shown_in_the_summary_tab(qt_app: QGuiApplication) -> None:
    page = Window()
    page.settings.choose("summary_provider", "gemini")
    page.settings.choose("summary_consent", ["gemini"])
    wait_until(lambda: page.named("summarizeButton").property("enabled") is True)
    page.click("summarizeButton")
    wait_until(lambda: page.named("summaryError").property("visible") is True)
    assert page.named("summaryError").property("text") == "Gemini rejected the API key"
    page.core.shutdown()


def test_the_settings_ask_only_for_what_the_provider_needs(qt_app: QGuiApplication) -> None:
    page = Window()
    page.run("show('settings')")
    QTest.qWait(300)
    assert page.named("summaryProvider").property("visible") is True
    assert page.named("summaryModel").property("visible") is False  # no provider yet
    assert page.named("apiKey").property("visible") is False

    page.settings.chooseSummaryProvider("anthropic")
    wait_until(lambda: page.named("apiKey").property("visible") is True)
    assert page.named("summaryModel").property("placeholderText") == "claude-opus-5-5"
    assert page.named("summaryBaseUrl").property("visible") is False
    assert page.named("saveKey").property("enabled") is False  # nothing typed yet

    page.settings.chooseSummaryProvider("openai_compatible")
    wait_until(lambda: page.named("summaryBaseUrl").property("visible") is True)
    assert page.named("summaryModel").property("placeholderText") == "model name"

    page.settings.chooseSummaryProvider("chatgpt")  # signs in instead of asking for a key
    wait_until(lambda: page.named("chatgptSignIn").property("visible") is True)
    assert page.named("chatgptSignIn").property("text") == "Continue with ChatGPT"
    assert page.named("apiKey").property("visible") is False
    assert page.named("summaryModel").property("visible") is False
    assert page.named("chatgptSignOut").property("visible") is False
    page.core.shutdown()
