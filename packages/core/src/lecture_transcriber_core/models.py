"""Whisper model catalog and the store that keeps them on disk."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from lecture_transcriber_core.download import Downloader, ProgressCallback
from lecture_transcriber_core.paths import models_dir
from lecture_transcriber_core.remote_file import RemoteFile

VAD_MODEL = "silero-v5.1.2"
"""The voice activity detection model every transcription uses to skip silences."""


class UnknownModelError(KeyError):
    """The requested model name is not in the catalog."""


@dataclass(frozen=True, slots=True)
class ModelSpec:
    """A downloadable GGML Whisper model."""

    name: str
    filename: str
    remote: RemoteFile


def load_catalog() -> dict[str, ModelSpec]:
    """Load the model catalog bundled with the package."""
    catalog_file = resources.files("lecture_transcriber_core").joinpath("catalog/models.json")
    entries = json.loads(catalog_file.read_text(encoding="utf-8"))["models"]
    return {
        entry["name"]: ModelSpec(
            name=entry["name"],
            filename=entry["filename"],
            remote=RemoteFile(entry["url"], entry["size"], entry["sha256"]),
        )
        for entry in entries
    }


class ModelStore:
    """Knows which models exist and keeps verified copies of them in one folder."""

    def __init__(
        self, folder: Path, catalog: Mapping[str, ModelSpec], downloader: Downloader
    ) -> None:
        self._folder = folder
        self._catalog = catalog
        self._downloader = downloader

    @classmethod
    def default(cls) -> "ModelStore":
        """Build the store used by the application (user data folder, bundled catalog)."""
        return cls(models_dir(), load_catalog(), Downloader())

    def specs(self) -> list[ModelSpec]:
        return list(self._catalog.values())

    def spec(self, name: str) -> ModelSpec:
        try:
            return self._catalog[name]
        except KeyError:
            known = ", ".join(sorted(self._catalog))
            raise UnknownModelError(f"unknown model {name!r}; known: {known}") from None

    def path_of(self, spec: ModelSpec) -> Path:
        """Return where the model lives (it may not be installed yet)."""
        return self._folder / spec.filename

    def is_installed(self, spec: ModelSpec) -> bool:
        return spec.remote.is_satisfied_by(self.path_of(spec))

    def ensure_installed(self, name: str, progress: ProgressCallback | None = None) -> Path:
        """Download the named model if needed and return its verified path."""
        spec = self.spec(name)
        return self._downloader.download(spec.remote, self.path_of(spec), progress)
