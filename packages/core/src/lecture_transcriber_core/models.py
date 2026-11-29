"""Model catalog and verified model downloads."""

import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from lecture_transcriber_core.download import Progress, download_verified, sha256_file
from lecture_transcriber_core.paths import models_dir


class UnknownModelError(KeyError):
    """The requested model name is not in the catalog."""


@dataclass(frozen=True, slots=True)
class ModelSpec:
    """A downloadable GGML Whisper model."""

    name: str
    filename: str
    url: str
    size: int
    sha256: str


def load_catalog() -> dict[str, ModelSpec]:
    """Load the bundled model catalog."""
    text = (
        resources.files("lecture_transcriber_core")
        .joinpath("catalog/models.json")
        .read_text(encoding="utf-8")
    )
    raw = json.loads(text)
    return {item["name"]: ModelSpec(**item) for item in raw["models"]}


def get_model(name: str, catalog: dict[str, ModelSpec] | None = None) -> ModelSpec:
    """Return a catalog entry or raise ``UnknownModelError``."""
    models = catalog if catalog is not None else load_catalog()
    try:
        return models[name]
    except KeyError:
        raise UnknownModelError(
            f"unknown model {name!r}; known: {', '.join(sorted(models))}"
        ) from None


def model_path(spec: ModelSpec) -> Path:
    """Return where a model lives on disk (it may not exist yet)."""
    return models_dir() / spec.filename


def is_model_installed(spec: ModelSpec) -> bool:
    """Return True if the model file exists with the expected size and SHA-256."""
    path = model_path(spec)
    return path.is_file() and path.stat().st_size == spec.size and sha256_file(path) == spec.sha256


def ensure_model(spec: ModelSpec, progress: Progress | None = None) -> Path:
    """Download the model if needed and return its verified path."""
    return download_verified(
        spec.url, model_path(spec), size=spec.size, sha256=spec.sha256, progress=progress
    )
