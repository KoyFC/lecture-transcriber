"""The first-run wizard: picks a language and a quality, then installs the model."""

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from lecture_transcriber_app.core_client import CoreClient
from lecture_transcriber_app.settings_controller import LANGUAGES
from lecture_transcriber_core.models import load_catalog
from lecture_transcriber_core.recommend import QUALITIES, recommend_model

_MEGABYTE = 1024 * 1024


class WizardController(QObject):
    changed = Signal()

    def __init__(self, core: CoreClient) -> None:
        super().__init__(core)
        self._core = core
        self._needed = False
        self._language = "auto"
        self._quality = "balanced"
        self._installing = False
        self._item = ""
        self._progress = 0.0
        self._message = ""
        core.ready.connect(self.check)
        core.eventReceived.connect(self._on_event)

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def needed(self) -> bool:
        return self._needed

    @Property(list, constant=True)  # type: ignore[arg-type]
    def languages(self) -> list[str]:
        return LANGUAGES

    @Property(list, constant=True)  # type: ignore[arg-type]
    def qualities(self) -> list[str]:
        return list(QUALITIES)

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def language(self) -> str:
        return self._language

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def quality(self) -> str:
        return self._quality

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def model(self) -> str:
        return self._recommended()

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def download(self) -> str:
        model = self._recommended()
        size = load_catalog()[model].remote.size
        return f"{model}: about {size // _MEGABYTE} MB to download"

    @Property(bool, notify=changed)  # type: ignore[arg-type]
    def installing(self) -> bool:
        return self._installing

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def item(self) -> str:
        return self._item

    @Property(float, notify=changed)  # type: ignore[arg-type]
    def progress(self) -> float:
        return self._progress

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def message(self) -> str:
        return self._message

    def _recommended(self) -> str:
        return recommend_model(self._language, self._quality)

    @Slot()
    def check(self) -> None:
        self._core.call("setup.status", {}, self._on_status)

    @Slot(str)
    def setLanguage(self, language: str) -> None:
        self._language = language
        self.changed.emit()

    @Slot(str)
    def setQuality(self, quality: str) -> None:
        self._quality = quality
        self.changed.emit()

    @Slot()
    def install(self) -> None:
        """Download the engine and the model, then keep them as the settings."""
        self._installing, self._message = True, ""
        self.changed.emit()
        model = self._recommended()
        self._core.call("install", {"model": model}, self._on_installed)

    def _on_status(self, reply: dict[str, Any]) -> None:
        if reply["ok"]:
            ready = reply["result"]["engine_installed"] and reply["result"]["model_installed"]
            self._needed = not ready
            self.changed.emit()

    def _on_installed(self, reply: dict[str, Any]) -> None:
        if not reply["ok"]:
            self._installing, self._message = False, reply["error"]
            self.changed.emit()
            return
        model = self._recommended()
        settings = {"language": self._language, "model": model}
        self._core.call("settings.set", settings, self._on_saved)

    def _on_saved(self, reply: dict[str, Any]) -> None:
        self._installing = False
        self._message = "" if reply["ok"] else reply["error"]
        self._needed = not reply["ok"]
        self.changed.emit()

    def _on_event(self, event: dict[str, Any]) -> None:
        if event["event"] == "progress" and event.get("stage") == "install" and self._installing:
            self._item = event["item"]
            self._progress = event["done"] / max(event["total"], 1)
            self.changed.emit()
