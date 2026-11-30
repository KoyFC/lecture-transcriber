"""Installing the whisper-server builds published in this repository's releases."""

import json
import os
import shutil
import sys
import tarfile
import zipfile
from collections.abc import Mapping
from importlib import resources
from pathlib import Path

from lecture_transcriber_core.download import Downloader, ProgressCallback
from lecture_transcriber_core.engine.errors import EngineNotFoundError
from lecture_transcriber_core.engine.launch import OPTIONAL_VARIANTS
from lecture_transcriber_core.engine.locate import EXECUTABLE, OVERRIDE_ENV, find_whisper_server
from lecture_transcriber_core.paths import engines_dir
from lecture_transcriber_core.remote_file import RemoteFile

_VERSION_MARKER = ".sha256"


def current_platform() -> str:
    return "windows" if sys.platform == "win32" else "linux"


def load_engine_catalog() -> dict[str, RemoteFile]:
    """Load the engine catalog bundled with the package, keyed like ``linux-vulkan``."""
    catalog_file = resources.files("lecture_transcriber_core").joinpath("catalog/engines.json")
    files = json.loads(catalog_file.read_text(encoding="utf-8"))["files"]
    return {key: RemoteFile(f["url"], f["size"], f["sha256"]) for key, f in files.items()}


def _extract(archive: Path, destination: Path) -> None:
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(destination)
    else:
        with tarfile.open(archive) as bundle:
            bundle.extractall(destination, filter="data")


class EngineStore:
    """Keeps one verified, unpacked build of whisper-server per variant (cpu, vulkan, cuda, ...)."""

    def __init__(
        self,
        folder: Path,
        catalog: Mapping[str, RemoteFile],
        downloader: Downloader,
        platform: str,
    ) -> None:
        self._folder = folder
        self._catalog = catalog
        self._downloader = downloader
        self._platform = platform

    @classmethod
    def default(cls) -> "EngineStore":
        return cls(engines_dir(), load_engine_catalog(), Downloader(), current_platform())

    def optional(self) -> dict[str, RemoteFile]:
        """The optional builds (cuda, openvino) that are published for this platform."""
        keys = {variant: f"{self._platform}-{variant}" for variant in OPTIONAL_VARIANTS}
        return {
            variant: self._catalog[key] for variant, key in keys.items() if key in self._catalog
        }

    def is_installed(self, variant: str) -> bool:
        return (self._folder / variant / EXECUTABLE).is_file()

    def remove(self, variant: str) -> None:
        shutil.rmtree(self._folder / variant, ignore_errors=True)

    def ensure_installed(self, variant: str, progress: ProgressCallback | None = None) -> Path:
        """Return the binary of ``variant``, downloading and unpacking it if it is not current."""
        remote = self._catalog.get(f"{self._platform}-{variant}")
        if remote is None:
            raise EngineNotFoundError(f"there is no {variant} engine for {self._platform}")
        target = self._folder / variant
        marker = target / _VERSION_MARKER
        if (
            (target / EXECUTABLE).is_file()
            and marker.exists()
            and marker.read_text() == remote.sha256
        ):
            return target / EXECUTABLE
        archive = self._downloader.download(remote, self._folder / f"{variant}.archive", progress)
        staging = self._folder / f"{variant}.tmp"
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        _extract(archive, staging)
        (staging / _VERSION_MARKER).write_text(remote.sha256)
        shutil.rmtree(target, ignore_errors=True)
        os.replace(staging, target)
        archive.unlink()
        return target / EXECUTABLE


def ensure_whisper_server(variant: str, progress: ProgressCallback | None = None) -> Path:
    """Return a whisper-server binary, installing it first unless the override variable is set."""
    if os.environ.get(OVERRIDE_ENV):
        return find_whisper_server(variant)
    return EngineStore.default().ensure_installed(variant, progress)
