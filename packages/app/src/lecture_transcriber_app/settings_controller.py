"""The settings page: reads and saves the settings and downloads models."""

import os
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_core.summary.providers import DEFAULT_MODELS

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
SUMMARY_PROVIDERS = [
    {"name": "none", "label": "Off"},
    {"name": "chatgpt", "label": "ChatGPT (your plan)"},
    {"name": "anthropic", "label": "Claude (API key)"},
    {"name": "gemini", "label": "Gemini (API key)"},
    {"name": "openai_compatible", "label": "OpenAI-compatible (OpenAI, Ollama, LM Studio...)"},
]
PROVIDER_NAMES = {
    "chatgpt": "ChatGPT",
    "anthropic": "Claude",
    "gemini": "Gemini",
    "openai_compatible": "your OpenAI-compatible provider",
}
CONSENT_EXTRAS = {
    "chatgpt": " It counts against your ChatGPT plan's limits.",
    "gemini": " On Gemini's free tier, Google may use what you send to improve its products.",
    "openai_compatible": " If the server runs on this computer, nothing leaves it.",
}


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
        self._summary_status: dict[str, bool] = {}  # which providers have a key saved
        self._chatgpt_email = ""  # empty: not signed in to ChatGPT
        self._chatgpt_models: list[dict[str, str]] = []
        self._signing_in = False
        self._cancelling = False  # the user gave up the sign-in: no error to show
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

    @Property(list, constant=True)  # type: ignore[arg-type]
    def summaryProviders(self) -> list[dict[str, str]]:
        return SUMMARY_PROVIDERS

    @Property(dict, constant=True)  # type: ignore[arg-type]
    def defaultModels(self) -> dict[str, str]:
        """The model each provider uses when none is typed in."""
        return DEFAULT_MODELS

    @Property(dict, notify=changed)  # type: ignore[arg-type]
    def summaryStatus(self) -> dict[str, bool]:
        """Which providers have an API key saved; the keys themselves stay in the core."""
        return self._summary_status

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def chatgptEmail(self) -> str:
        """The ChatGPT account signed in; empty if none."""
        return self._chatgpt_email

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def chatgptModels(self) -> list[dict[str, str]]:
        """The models of the ChatGPT account, after the choice of the first one available."""
        return [{"name": "", "label": "First available"}, *self._chatgpt_models]

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def signingIn(self) -> bool:
        """Whether a ChatGPT sign-in is waiting for the browser."""
        return self._signing_in

    @Slot()
    def signInChatGpt(self) -> None:
        self._signing_in, self._message = True, ""
        self.changed.emit()
        self._core.call("chatgpt.sign_in", {}, self._on_signed_in)

    @Slot()
    def cancelSignIn(self) -> None:
        self._cancelling = True
        self._core.call("chatgpt.cancel_sign_in", {}, lambda reply: None)

    def _on_signed_in(self, reply: dict[str, Any]) -> None:
        self._signing_in = False
        self._message = "" if reply["ok"] or self._cancelling else reply["error"]
        self._cancelling = False
        if reply["ok"]:
            self._chatgpt_email = reply["result"]["email"]
            self._core.call("chatgpt.models", {}, self._on_chatgpt_models)
        self._core.call("summary.status", {}, self._on_summary_status)
        self._core.call("chatgpt.account", {}, self._on_chatgpt_account)
        self.changed.emit()

    @Slot()
    def signOutChatGpt(self) -> None:
        self._core.call("chatgpt.sign_out", {}, self._on_signed_out)

    def _on_signed_out(self, reply: dict[str, Any]) -> None:
        self._chatgpt_email, self._chatgpt_models = "", []
        self._message = ""
        if not reply["ok"]:
            self._message = reply["error"]
        elif not reply["result"]["revoked"]:
            self._message = (
                "Signed out here, but OpenAI did not confirm it. "
                "You can also disconnect the app in ChatGPT's settings."
            )
        self._core.call("summary.status", {}, self._on_summary_status)
        self.changed.emit()

    def _on_chatgpt_account(self, reply: dict[str, Any]) -> None:
        if reply["ok"] and reply["result"]["email"]:
            self._chatgpt_email = reply["result"]["email"]
            self._core.call("chatgpt.models", {}, self._on_chatgpt_models)
            self.changed.emit()

    def _on_chatgpt_models(self, reply: dict[str, Any]) -> None:
        if reply["ok"]:
            self._chatgpt_models = reply["result"]
            self.changed.emit()

    @Slot(str, result=str)
    def providerName(self, provider: str) -> str:
        return PROVIDER_NAMES.get(provider, provider)

    @Slot(str, result=str)
    def consentText(self, provider: str) -> str:
        """What the user must accept before a transcript is sent to ``provider``."""
        return (
            f"The text of this transcript (not the audio) will be sent to "
            f"{self.providerName(provider)} to make the summary, and its terms of use and "
            "privacy policy apply to it. Make sure the lecturer allowed the recording and that "
            "your university's rules allow sharing it with this service."
            f"{CONSENT_EXTRAS.get(provider, '')} Lecture Transcriber is not affiliated with "
            "OpenAI, Anthropic or Google. Continue?"
        )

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
        self._core.call("summary.status", {}, self._on_summary_status)

    @Slot(str, "QVariant")
    def choose(self, name: str, value: Any) -> None:
        """Save a setting; a microphone of ``None`` is the system default."""
        self._core.call("settings.set", {name: value}, self._on_values)

    @Slot(str)
    def chooseSummaryProvider(self, provider: str) -> None:
        """Use ``provider`` for summaries; the model typed in for another one no longer applies."""
        if provider != self._values.get("summary_provider"):
            changes = {"summary_provider": provider, "summary_model": ""}
            self._core.call("settings.set", changes, self._on_values)

    @Slot(str, str)
    def saveKey(self, provider: str, key: str) -> None:
        """Keep the API key of ``provider`` in the system keyring."""
        self._core.call("summary.set_key", {"provider": provider, "key": key}, self._on_key_changed)

    @Slot(str)
    def clearKey(self, provider: str) -> None:
        self._core.call("summary.clear_key", {"provider": provider}, self._on_key_changed)

    def _on_key_changed(self, reply: dict[str, Any]) -> None:
        self._message = "" if reply["ok"] else reply["error"]
        self._core.call("summary.status", {}, self._on_summary_status)
        self.changed.emit()

    def _on_summary_status(self, reply: dict[str, Any]) -> None:
        if reply["ok"]:
            self._summary_status = reply["result"]
            self.changed.emit()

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
