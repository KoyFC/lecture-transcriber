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
from lecture_transcriber_app.settings_controller import QUEUE_ORDER_LABELS, SettingsController

# A daemon with one microphone and two models, only "tiny" installed; it keeps the settings.
SCRIPT = """
import sys, json
values = {'microphone': None, 'language': 'auto', 'model': None, 'device': 'auto'}
installed = {'tiny': True, 'small': False}
openvino = {'installed': False}
def send(message):
    print(json.dumps(message), flush=True)
for line in sys.stdin:
    r = json.loads(line)
    result = None
    if r['cmd'] == 'settings.set':
        values.update(r['args'])
    if r['cmd'] == 'install':
        send({'event': 'progress', 'stage': 'install', 'item': 'small', 'done': 1, 'total': 4})
        installed['small'] = True
    if r['cmd'] == 'models.remove':
        if r['args']['name'] == values['model']:
            send({'id': r['id'], 'ok': False, 'error': 'tiny is in use'})
            continue
        installed[r['args']['name']] = False
    if r['cmd'] == 'engines.install':
        openvino['installed'] = True
    if r['cmd'] == 'engines.remove':
        openvino['installed'] = False
    if r['cmd'] == 'engines.list':
        result = [{'variant': 'openvino', 'size': 104857600, **openvino}]
    if r['cmd'] == 'devices.gpus':
        result = [{'name': 'Intel Arc', 'intel': True, 'integrated': True}]
    if r['cmd'] in ('settings.get', 'settings.set'):
        result = values
    if r['cmd'] == 'devices.microphones':
        result = [{'name': 'USB mic', 'default': False}]
    if r['cmd'] == 'models.list':
        sizes = {'tiny': 77 * 1024 * 1024, 'small': 1536 * 1024 * 1024}
        use = lambda n: 'model' if n == values['model'] else ''
        result = [{'name': n, 'size': sizes[n], 'installed': i, 'in_use': use(n)}
                  for n, i in installed.items()]
        result.append({'name': 'stream', 'kind': 'streaming', 'size': 1, 'installed': False})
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


def values(settings: SettingsController) -> dict[str, Any]:
    return cast(dict[str, Any], settings.values)


def models(settings: SettingsController) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], settings.models)


def engines(settings: SettingsController) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], settings.engines)


def devices(settings: SettingsController) -> list[str]:
    return cast(list[str], settings.devices)


def started() -> tuple[CoreClient, SettingsController]:
    core = CoreClient([sys.executable, "-c", SCRIPT])
    settings = SettingsController(core)
    core.start()
    settings.load()
    return core, settings


def test_load_reads_settings_microphones_and_models(qt_app: QGuiApplication) -> None:
    core, settings = started()
    wait_until(lambda: len(models(settings)) == 2)
    assert cast(list[str], settings.microphones) == ["System default", "USB mic"]
    assert [m["label"] for m in models(settings)] == ["tiny · 77 MB", "small · 1.5 GB (download)"]
    assert values(settings)["language"] == "auto"
    core.shutdown()


def test_the_mixed_spanish_and_english_language_is_offered(qt_app: QGuiApplication) -> None:
    core, settings = started()
    assert "es+en" in cast(list[str], settings.languages)
    core.shutdown()


def test_a_streaming_model_is_offered_for_the_live_text_only(qt_app: QGuiApplication) -> None:
    core, settings = started()
    wait_until(lambda: len(models(settings)) == 2)
    assert [m["name"] for m in models(settings)] == ["tiny", "small"]
    live_models = cast(list[dict[str, Any]], settings.liveModels)
    assert live_models[-1]["label"] == "stream · 0 MB (download)"
    core.shutdown()


def catalog(settings: SettingsController) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], settings.catalog)


def test_the_catalog_lists_the_installed_models_first_with_their_use(
    qt_app: QGuiApplication,
) -> None:
    core, settings = started()
    wait_until(lambda: len(models(settings)) == 2)
    settings.choose("model", "tiny")
    wait_until(lambda: values(settings).get("model") == "tiny")
    settings.load()
    wait_until(lambda: catalog(settings)[0]["inUse"] == "Model")
    assert [(m["name"], m["installed"], m["sizeLabel"]) for m in catalog(settings)] == [
        ("tiny", True, "77 MB"),
        ("small", False, "1.5 GB"),
        ("stream", False, "0 MB"),
    ]
    assert str(settings.installedSummary) == "1 model installed · 77 MB"
    core.shutdown()


def test_installing_from_the_manager_does_not_choose_the_model(qt_app: QGuiApplication) -> None:
    core, settings = started()
    wait_until(lambda: len(models(settings)) == 2)
    settings.installModel("small")
    assert str(settings.installingFor) == "manager"
    wait_until(lambda: str(settings.installing) == "" and len(catalog(settings)) == 3)
    wait_until(lambda: all(m["installed"] for m in catalog(settings)[:2]))
    assert "model" not in values(settings) or values(settings)["model"] is None
    assert str(settings.installedSummary) == "2 models installed · 1.6 GB"
    core.shutdown()


def test_removing_a_model_updates_the_list_and_a_refusal_is_shown(
    qt_app: QGuiApplication,
) -> None:
    core, settings = started()
    wait_until(lambda: len(models(settings)) == 2)
    settings.choose("model", "tiny")
    wait_until(lambda: values(settings).get("model") == "tiny")
    settings.removeModel("tiny")
    wait_until(lambda: str(settings.message) == "tiny is in use")
    settings.installModel("small")
    wait_until(lambda: str(settings.installing) == "" and catalog(settings)[1]["installed"])
    settings.removeModel("small")
    wait_until(lambda: not catalog(settings)[1]["installed"])
    assert str(settings.message) == ""
    core.shutdown()


def test_choosing_an_installed_model_saves_it(qt_app: QGuiApplication) -> None:
    core, settings = started()
    wait_until(lambda: len(models(settings)) == 2)
    settings.chooseModel("tiny")
    wait_until(lambda: values(settings).get("model") == "tiny")
    core.shutdown()


def test_choosing_a_missing_model_downloads_it_first(qt_app: QGuiApplication) -> None:
    core, settings = started()
    wait_until(lambda: len(models(settings)) == 2)
    settings.chooseModel("small")
    assert str(settings.installing) == "small"
    wait_until(lambda: values(settings).get("model") == "small")
    assert str(settings.installing) == ""
    assert [m["label"] for m in models(settings)] == ["tiny · 77 MB", "small · 1.5 GB"]
    core.shutdown()


def test_a_download_says_what_it_is_for_and_how_far_it_is(qt_app: QGuiApplication) -> None:
    core, settings = started()
    wait_until(lambda: len(models(settings)) == 2)
    settings.chooseModel("small")
    assert str(settings.installingFor) == "model"
    assert str(settings.downloadLabel) == "Downloading small…"  # nothing reported yet
    core.eventReceived.emit(
        {"event": "progress", "stage": "install", "item": "small", "done": 1, "total": 4}
    )
    assert str(settings.downloadLabel) == "Downloading small… 25%"
    wait_until(lambda: values(settings).get("model") == "small")
    assert str(settings.downloadLabel) == ""
    assert str(settings.installingFor) == ""
    core.shutdown()


def test_the_live_model_is_optional_and_downloaded_when_missing(qt_app: QGuiApplication) -> None:
    core, settings = started()
    wait_until(lambda: len(models(settings)) == 2)
    live_models = cast(list[dict[str, Any]], settings.liveModels)
    assert [m["name"] for m in live_models] == ["", "tiny", "small", "stream"]  # streaming too
    assert live_models[0]["label"] == "Same as model"
    settings.chooseLiveModel("small")
    assert str(settings.installing) == "small"
    wait_until(lambda: values(settings).get("live_model") == "small")
    assert "model" not in values(settings) or values(settings)["model"] is None
    settings.chooseLiveModel("")
    wait_until(lambda: values(settings).get("live_model") is None)
    core.shutdown()


def test_the_system_default_microphone_is_saved_as_null(qt_app: QGuiApplication) -> None:
    core, settings = started()
    settings.choose("microphone", "USB mic")
    wait_until(lambda: values(settings).get("microphone") == "USB mic")
    settings.choose("microphone", None)
    wait_until(lambda: values(settings).get("microphone") is None)
    core.shutdown()


def test_only_the_gpu_devices_that_exist_are_offered(qt_app: QGuiApplication) -> None:
    core, settings = started()
    assert devices(settings) == ["auto", "cpu"]  # nothing is known about the GPUs yet
    wait_until(lambda: "igpu" in devices(settings))
    assert devices(settings) == ["auto", "igpu", "cpu"]  # the fake daemon has one integrated GPU
    settings.choose("device", "gpu")
    wait_until(lambda: values(settings).get("device") == "gpu")
    assert devices(settings) == ["auto", "gpu", "igpu", "cpu"]  # a saved device stays in the list
    core.shutdown()


def test_the_engine_note_needs_an_intel_integrated_gpu(qt_app: QGuiApplication) -> None:
    core, settings = started()
    wait_until(lambda: any("igpu" in e["label"] for e in engines(settings)))
    settings._gpus = [{"intel": True, "integrated": False}]  # pyright: ignore[reportPrivateUsage]
    assert engines(settings)[0]["label"] == "openvino (100 MB)"
    core.shutdown()


def test_an_optional_engine_is_offered_downloaded_and_removed(qt_app: QGuiApplication) -> None:
    core, settings = started()
    wait_until(lambda: any("igpu" in e["label"] for e in engines(settings)))
    assert engines(settings)[0]["label"] == "openvino (100 MB) - uses the GPU only with igpu"
    settings.installEngine("openvino")
    wait_until(lambda: engines(settings)[0]["installed"])
    assert str(settings.installing) == ""
    settings.removeEngine("openvino")
    wait_until(lambda: not engines(settings)[0]["installed"])
    core.shutdown()


def test_the_detected_gpus_are_listed_by_name_and_kind(qt_app: QGuiApplication) -> None:
    core, settings = started()
    assert settings.detectedDevices == []  # nothing is known about the GPUs yet
    assert settings.searchingDevices
    wait_until(lambda: settings.detectedDevices != [])
    assert not settings.searchingDevices
    assert settings.detectedDevices == [{"name": "Intel Arc", "kind": "Integrated GPU"}]
    settings._gpus = [{"name": "RTX", "intel": False, "integrated": False}]  # pyright: ignore[reportPrivateUsage]
    assert settings.detectedDevices == [{"name": "RTX", "kind": "Dedicated GPU"}]
    core.shutdown()


def test_the_queue_orders_have_plain_names() -> None:
    labels = {o["name"]: o["label"] for o in QUEUE_ORDER_LABELS}
    assert set(labels) == {"oldest_first", "newest_first"}  # what the core accepts
    assert not any("fifo" in label.lower() or "lifo" in label.lower() for label in labels.values())
