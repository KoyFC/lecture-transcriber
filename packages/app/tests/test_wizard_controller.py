import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import cast

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QGuiApplication

from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.wizard_controller import WizardController

# A daemon that has nothing installed until it is asked to install; it remembers the settings.
SCRIPT = """
import sys, json
installed = False
def send(message):
    print(json.dumps(message), flush=True)
for line in sys.stdin:
    r = json.loads(line)
    result = None
    if r['cmd'] == 'setup.status':
        result = {'engine_installed': installed, 'model_installed': installed, 'settings': {}}
    if r['cmd'] == 'install':
        send({'event': 'progress', 'stage': 'install', 'item': 'engine-cpu', 'done': 1, 'total': 2})
        installed = True
    if r['cmd'] == 'settings.set':
        open(sys.argv[1], 'w').write(json.dumps(r['args']))
    send({'id': r['id'], 'ok': True, 'result': result})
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


def test_the_wizard_recommends_a_model_for_the_choices(qt_app: QGuiApplication) -> None:
    wizard = WizardController(CoreClient(["unused"]))
    assert wizard.model == "small"
    wizard.setLanguage("en")
    wizard.setQuality("fast")
    assert wizard.model == "tiny.en"
    assert "tiny.en: about" in str(wizard.download)


def test_it_appears_when_nothing_is_installed_and_installs_the_choice(
    qt_app: QGuiApplication, tmp_path: Path
) -> None:
    saved = tmp_path / "saved.json"
    core = CoreClient([sys.executable, "-c", SCRIPT, str(saved)])
    wizard = WizardController(core)
    core.start()
    wait_until(lambda: bool(wizard.needed))
    wizard.setLanguage("es")
    wizard.setQuality("accurate")
    wizard.install()
    assert wizard.installing
    wait_until(lambda: not wizard.needed)
    assert not wizard.installing
    assert cast(str, wizard.item) == "engine-cpu"
    assert saved.read_text() == '{"language": "es", "model": "large-v3-turbo"}'
    core.shutdown()
