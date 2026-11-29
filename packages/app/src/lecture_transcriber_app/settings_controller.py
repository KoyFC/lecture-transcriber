"""The settings page: reads and saves the settings and downloads models."""

from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from lecture_transcriber_app.core_client import CoreClient

LANGUAGES = ["auto", "en", "es", "fr", "de", "it", "pt"]
DEVICES = ["auto", "gpu", "cpu"]


class SettingsController(QObject):
    changed = Signal()

    def __init__(self, core: CoreClient) -> None:
        super().__init__(core)
        self._core = core
        self._values: dict[str, Any] = {}
        self._microphones: list[str] = []
        self._models: list[dict[str, Any]] = []
        self._installing = ""  # the model being downloaded
        self._progress = 0.0
        self._message = ""
        core.eventReceived.connect(self._on_event)

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def microphones(self) -> list[str]:
        return ["System default", *self._microphones]

    @Property(list, notify=changed)  # type: ignore[arg-type]
    def models(self) -> list[dict[str, Any]]:
        return self._models

    @Property(list, constant=True)  # type: ignore[arg-type]
    def languages(self) -> list[str]:
        return LANGUAGES

    @Property(list, constant=True)  # type: ignore[arg-type]
    def devices(self) -> list[str]:
        return DEVICES

    @Property(dict, notify=changed)  # type: ignore[arg-type]
    def values(self) -> dict[str, Any]:
        return self._values

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def installing(self) -> str:
        return self._installing

    @Property(float, notify=changed)  # type: ignore[arg-type]
    def progress(self) -> float:
        return self._progress

    @Property(str, notify=changed)  # type: ignore[arg-type]
    def message(self) -> str:
        return self._message

    @Slot()
    def load(self) -> None:
        self._core.call("settings.get", {}, self._on_values)
        self._core.call("devices.microphones", {}, self._on_microphones)
        self._core.call("models.list", {}, self._on_models)

    @Slot(str, "QVariant")
    def choose(self, name: str, value: Any) -> None:
        """Save a setting; a microphone of ``None`` is the system default."""
        self._core.call("settings.set", {name: value}, self._on_values)

    @Slot(str)
    def chooseModel(self, model: str) -> None:
        """Use ``model``, downloading it first if it is not installed."""
        if any(m["name"] == model and m["installed"] for m in self._models):
            self.choose("model", model)
            return
        self._installing, self._progress, self._message = model, 0.0, ""
        self.changed.emit()
        self._core.call("install", {"model": model}, lambda reply: self._on_installed(model, reply))

    def _on_installed(self, model: str, reply: dict[str, Any]) -> None:
        self._installing = ""
        if reply["ok"]:
            self.load()
            self.choose("model", model)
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
                {**m, "label": m["name"] + ("" if m["installed"] else " (download)")}
                for m in reply["result"]
            ]
            self.changed.emit()

    def _on_event(self, event: dict[str, Any]) -> None:
        if event["event"] == "progress" and event.get("stage") == "install" and self._installing:
            self._progress = event["done"] / max(event["total"], 1)
            self.changed.emit()
