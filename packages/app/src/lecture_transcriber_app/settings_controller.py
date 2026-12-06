"""The settings page: reads and saves the settings and downloads models."""

import os
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from lecture_transcriber_app.core_client import CoreClient

_MEGABYTE = 1024 * 1024
LANGUAGES = ["auto", "en", "es", "es+en", "fr", "de", "it", "pt"]
SCROLL_SPEED_LABELS = [
    {"name": "slow", "label": "Slow"},
    {"name": "normal", "label": "Normal"},
    {"name": "fast", "label": "Fast"},
    {"name": "very_fast", "label": "Very fast"},
]
QUEUE_ORDER_LABELS = [
    {"name": "oldest_first", "label": "Oldest first"},
    {"name": "newest_first", "label": "Newest first"},
]


def size_label(size: int) -> str:
    """A size as a person reads it: ``466 MB``, or ``1.5 GB`` from a gigabyte on."""
    megabytes = size / _MEGABYTE
    if megabytes >= 1024:
        return f"{megabytes / 1024:.1f} GB"
    return f"{round(megabytes)} MB"


class SettingsController(QObject):
    changed = Signal()

    def __init__(self, core: CoreClient) -> None:
        super().__init__(core)
        self._core = core
        self._values: dict[str, Any] = {}
        self._microphones: list[str] = []
        self._models: list[dict[str, Any]] = []
        self._engines: list[dict[str, Any]] = []  # the optional ones, as the core lists them
        self._gpus: list[dict[str, Any]] = []
        self._gpus_asked = False  # the core has answered about the GPUs, with some or none
        self._installing = ""  # the model or engine being downloaded
        self._installing_for = ""  # what it is downloaded for: a setting, or "engine"
        self._progress = -1.0  # of the file being downloaded; -1 until the core reports it
        self._message = ""
        core.eventReceived.connect(self._on_event)

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def microphones(self) -> list[str]:
        return ["System default", *self._microphones]

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def models(self) -> list[dict[str, Any]]:
        """The models that can transcribe the final text (streaming ones only give live text)."""
        return [m for m in self._models if m.get("kind") != "streaming"]

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def catalog(self) -> list[dict[str, Any]]:
        """Every model for the Models page, the installed ones first, each in catalog order."""
        chosen = self._values.get("model"), self._values.get("live_model")
        rows = [
            {
                "name": m["name"],
                "kind": m.get("kind", "whisper"),
                "installed": m["installed"],
                "isModel": m["name"] == chosen[0],
                "isLiveModel": m["name"] == chosen[1],
                "inUse": " and ".join(
                    label
                    for label, used in (
                        ("Model", m["name"] == chosen[0]),
                        ("Live model", m["name"] == chosen[1]),
                    )
                    if used
                ),
                "sizeLabel": m["sizeLabel"],
            }
            for m in self._models
        ]
        return sorted(rows, key=lambda row: not row["installed"])

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def installedSummary(self) -> str:
        """How many models are installed and how much room they take, for the Models page."""
        installed = [m for m in self._models if m["installed"]]
        if not installed:
            return "No models installed"
        noun = "model" if len(installed) == 1 else "models"
        total = size_label(sum(m["size"] for m in installed))
        return f"{len(installed)} {noun} installed · {total}"

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def liveModels(self) -> list[dict[str, Any]]:
        """The models for the text shown while recording, after the choice of using the model."""
        return [{"name": "", "label": "Same as model"}, *self._models]

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def engines(self) -> list[dict[str, Any]]:
        """The optional engines, each with a label and whether to suggest it for this computer."""
        # the only optional engine is OpenVINO, which only runs on an Intel integrated GPU
        suits = any(gpu["intel"] and gpu["integrated"] for gpu in self._gpus)
        note = " - uses the GPU only with igpu" if suits else ""
        return [
            {
                **engine,
                "label": f"{engine['variant']} ({engine['size'] // _MEGABYTE} MB)" + note,
            }
            for engine in self._engines
        ]

    @Property(list, constant=True)  # type: ignore[arg-type]
    def languages(self) -> list[str]:
        return LANGUAGES

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def devices(self) -> list[str]:
        """The devices to offer: gpu and igpu only if there is such a GPU, or one is saved."""
        chosen = self._values.get("device")
        discrete = any(not gpu["integrated"] for gpu in self._gpus)
        integrated = any(gpu["integrated"] for gpu in self._gpus)
        return [
            device
            for device, offered in (
                ("auto", True),
                ("gpu", discrete),
                ("igpu", integrated),
                ("cpu", True),
            )
            if offered or device == chosen
        ]

    @Property(list, constant=True)  # type: ignore[arg-type]
    def scrollSpeeds(self) -> list[dict[str, str]]:
        return SCROLL_SPEED_LABELS

    @Property(bool, constant=True)  # type: ignore[arg-type]
    def debugWheel(self) -> bool:
        """Whether to log every wheel and touchpad event (``LECTURE_TRANSCRIBER_DEBUG_WHEEL``)."""
        return bool(os.environ.get("LECTURE_TRANSCRIBER_DEBUG_WHEEL"))

    @Property(list, constant=True)  # type: ignore[arg-type]
    def queueOrders(self) -> list[dict[str, str]]:
        return QUEUE_ORDER_LABELS

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def detectedDevices(self) -> list[dict[str, str]]:
        """The GPUs found, each with its name and kind; empty if none or not known yet."""
        return [
            {
                "name": gpu["name"],
                "kind": "Integrated GPU" if gpu["integrated"] else "Dedicated GPU",
            }
            for gpu in self._gpus
        ]

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def searchingDevices(self) -> bool:
        """Whether the core has not yet answered which GPUs there are."""
        return not self._gpus_asked

    @Property(dict, notify=changed)  # type: ignore[arg-type]
    def values(self) -> dict[str, Any]:
        return self._values

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def installing(self) -> str:
        return self._installing

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def installingFor(self) -> str:
        """What the download is for: "model", "live_model" or "engine"; empty if none."""
        return self._installing_for

    @Property(float, notify=changed)  # type: ignore[arg-type]
    def progress(self) -> float:
        """How much of the file being downloaded has arrived, 0 to 1; -1 while unknown."""
        return self._progress

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def downloadLabel(self) -> str:
        """What is being downloaded and how far it is, to show anywhere; empty if nothing."""
        if not self._installing:
            return ""
        percent = f" {round(self._progress * 100)}%" if self._progress >= 0 else ""
        return f"Downloading {self._installing}…{percent}"

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def message(self) -> str:
        return self._message

    @Slot()
    def load(self) -> None:
        self._core.call("settings.get", {}, self._on_values)
        self._core.call("devices.microphones", {}, self._on_microphones)
        self._core.call("models.list", {}, self._on_models)
        self._core.call("engines.list", {}, self._on_engines)
        self._core.call("devices.gpus", {}, self._on_gpus)

    @Slot(str, "QVariant")
    def choose(self, name: str, value: Any) -> None:
        """Save a setting; a microphone of ``None`` is the system default."""
        self._core.call("settings.set", {name: value}, self._on_values)

    @Slot(str)
    def chooseModel(self, model: str) -> None:
        """Use ``model``, downloading it first if it is not installed."""
        self._use_model("model", model)

    @Slot(str)
    def chooseLiveModel(self, model: str) -> None:
        """Use ``model`` for the text shown while recording; empty means the same as the model."""
        if model == "":
            self.choose("live_model", None)
        else:
            self._use_model("live_model", model)

    def _use_model(self, setting: str, model: str) -> None:
        if any(m["name"] == model and m["installed"] for m in self._models):
            self.choose(setting, model)
            return
        self._start_download(model, setting)
        self._core.call(
            "install", {"model": model}, lambda reply: self._on_installed(setting, model, reply)
        )

    @Slot(str)
    def installModel(self, name: str) -> None:
        """Download ``name`` from the Models page, without choosing it in any setting."""
        self._start_download(name, "manager")
        self._core.call("install", {"model": name}, self._on_downloaded)

    @Slot(str)
    def removeModel(self, name: str) -> None:
        self._core.call("models.remove", {"name": name}, self._on_removed)

    def _on_downloaded(self, reply: dict[str, Any]) -> None:
        self._installing = self._installing_for = ""
        self._message = "" if reply["ok"] else reply["error"]
        self.load()
        self.changed.emit()

    def _on_removed(self, reply: dict[str, Any]) -> None:
        self._message = "" if reply["ok"] else reply["error"]
        self.load()
        self.changed.emit()

    @Slot(str)
    def installEngine(self, variant: str) -> None:
        self._start_download(variant, "engine")
        self._core.call("engines.install", {"variant": variant}, self._on_engine_changed)

    def _start_download(self, item: str, purpose: str) -> None:
        self._installing, self._installing_for = item, purpose
        self._progress, self._message = -1.0, ""
        self.changed.emit()

    @Slot(str)
    def removeEngine(self, variant: str) -> None:
        self._core.call("engines.remove", {"variant": variant}, self._on_engine_changed)

    def _on_engine_changed(self, reply: dict[str, Any]) -> None:
        self._installing = self._installing_for = ""
        self._message = "" if reply["ok"] else reply["error"]
        self.load()
        self.changed.emit()

    def _on_installed(self, setting: str, model: str, reply: dict[str, Any]) -> None:
        self._installing = self._installing_for = ""
        if reply["ok"]:
            self.load()
            self.choose(setting, model)
        else:
            self._message = reply["error"]
        self.changed.emit()

    def _on_values(self, reply: dict[str, Any]) -> None:
        self._message = "" if reply["ok"] else reply["error"]
        if reply["ok"]:
            self._values = reply["result"]
        self.changed.emit()

    def _on_microphones(self, reply: dict[str, Any]) -> None:
        if reply["ok"]:
            self._microphones = [m["name"] for m in reply["result"]]
            self.changed.emit()

    def _on_models(self, reply: dict[str, Any]) -> None:
        if reply["ok"]:
            self._models = [
                {
                    **m,
                    "label": f"{m['name']} · {size_label(m['size'])}"
                    + ("" if m["installed"] else " (download)"),
                    "sizeLabel": size_label(m["size"]),
                }
                for m in reply["result"]
            ]
            self.changed.emit()

    def _on_engines(self, reply: dict[str, Any]) -> None:
        if reply["ok"]:
            self._engines = reply["result"]
            self.changed.emit()

    def _on_gpus(self, reply: dict[str, Any]) -> None:
        self._gpus_asked = True
        if reply["ok"]:
            self._gpus = reply["result"]
        self.changed.emit()

    def _on_event(self, event: dict[str, Any]) -> None:
        if event["event"] == "progress" and event.get("stage") == "install" and self._installing:
            self._progress = event["done"] / max(event["total"], 1)
            self.changed.emit()
