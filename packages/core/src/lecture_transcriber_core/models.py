"""Model catalog (Whisper and streaming recognizers) and the store that keeps them on disk."""

import json
import shutil
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from lecture_transcriber_core.download import Downloader, ProgressCallback
from lecture_transcriber_core.paths import models_dir
from lecture_transcriber_core.remote_file import RemoteFile

VAD_MODEL = "silero-v5.1.2"
"""The voice activity detection model every transcription uses to skip silences."""


class UnknownModelError(KeyError):
    """The requested model name is not in the catalog."""


@dataclass(frozen=True, slots=True)
class ModelSpec:
    """A downloadable model: a GGML Whisper model, or a streaming recognizer of several files.

    A streaming model lives in its own folder: ``filename`` (with that folder) is its encoder and
    ``extra_files`` are the other files, named relative to the same folder.
    """

    name: str
    filename: str
    remote: RemoteFile
    openvino_encoder: tuple[RemoteFile, RemoteFile] | None = None  # the .xml and the .bin
    kind: str = "whisper"  # "whisper" or "streaming"
    extra_files: tuple[tuple[str, RemoteFile], ...] = ()


def _encoder(entry: dict[str, Any] | None) -> tuple[RemoteFile, RemoteFile] | None:
    if entry is None:
        return None
    return tuple(RemoteFile(f["url"], f["size"], f["sha256"]) for f in (entry["xml"], entry["bin"]))  # type: ignore[return-value]


def load_catalog() -> dict[str, ModelSpec]:
    """Load the model catalog bundled with the package."""
    catalog_file = resources.files("lecture_transcriber_core").joinpath("catalog/models.json")
    entries = json.loads(catalog_file.read_text(encoding="utf-8"))["models"]
    return {
        entry["name"]: ModelSpec(
            name=entry["name"],
            filename=entry["filename"],
            remote=RemoteFile(entry["url"], entry["size"], entry["sha256"]),
            openvino_encoder=_encoder(entry.get("openvino_encoder")),
            kind=entry.get("kind", "whisper"),
            extra_files=tuple(
                (f["filename"], RemoteFile(f["url"], f["size"], f["sha256"]))
                for f in entry.get("extra_files", ())
            ),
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

    def _files(self, spec: ModelSpec) -> list[tuple[RemoteFile, Path]]:
        """Every file of the model: the main one, then the extra ones next to it."""
        folder = self.path_of(spec).parent
        extra = [(remote, folder / filename) for filename, remote in spec.extra_files]
        return [(spec.remote, self.path_of(spec)), *extra]

    def size_of(self, spec: ModelSpec) -> int:
        """Return the bytes to download for the whole model."""
        return sum(remote.size for remote, _ in self._files(spec))

    def is_installed(self, spec: ModelSpec) -> bool:
        return all(remote.is_satisfied_by(path) for remote, path in self._files(spec))

    def ensure_installed(self, name: str, progress: ProgressCallback | None = None) -> Path:
        """Download the named model if needed and return the verified path of its main file."""
        spec = self.spec(name)
        for remote, path in self._files(spec):
            self._downloader.download(remote, path, progress)
        return self.path_of(spec)

    def remove(self, name: str) -> None:
        """Delete the files of the named model, its OpenVINO encoder included."""
        spec = self.spec(name)
        for _, path in [*self._files(spec), *self._encoder_files(spec)]:
            path.unlink(missing_ok=True)
        if spec.kind == "streaming":  # it lives in a folder of its own
            shutil.rmtree(self.path_of(spec).parent, ignore_errors=True)

    def _encoder_files(self, spec: ModelSpec) -> list[tuple[RemoteFile, Path]]:
        """Where whisper.cpp looks for the encoder: next to the model, named after it."""
        if spec.openvino_encoder is None:
            return []
        stem = self.path_of(spec).with_suffix("")
        files = zip(spec.openvino_encoder, ("xml", "bin"), strict=True)
        return [
            (remote, Path(f"{stem}-encoder-openvino.{extension}")) for remote, extension in files
        ]

    def encoder_installed(self, spec: ModelSpec) -> bool:
        files = self._encoder_files(spec)
        return bool(files) and all(remote.is_satisfied_by(path) for remote, path in files)

    def ensure_openvino_encoder(self, name: str, progress: ProgressCallback | None = None) -> None:
        """Download the OpenVINO encoder of the named model, if it has one."""
        for remote, path in self._encoder_files(self.spec(name)):
            self._downloader.download(remote, path, progress)
