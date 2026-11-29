"""Choosing how to run the engine: on a GPU or on the CPU."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from lecture_transcriber_core.engine.devices import parse_vulkan_devices
from lecture_transcriber_core.engine.errors import EngineError, EngineStartError
from lecture_transcriber_core.engine.process import EngineProcess

DEVICES = ("auto", "gpu", "cpu")


@dataclass(frozen=True, slots=True)
class EngineLaunch:
    """Everything needed to start the engine, and a description of where it will run."""

    command: list[str]
    model: Path
    extra_args: list[str]
    description: str

    def make(self) -> EngineProcess:
        return EngineProcess(self.command, self.model, extra_args=self.extra_args)


def prepare_engine(
    device: str,
    model: Path,
    vad_model: Path,
    command_for: Callable[[str], list[str]],
) -> EngineLaunch:
    """Decide where to run the engine.

    ``device`` is "cpu"; "gpu", which uses a discrete GPU (or any GPU if there is no discrete
    one) and fails if there is none; or "auto", which uses a discrete GPU if there is one and the
    CPU otherwise. ``command_for`` returns the command line of the "cpu" or "vulkan" build.
    """
    vad = ["--vad-model", str(vad_model)]
    cpu = EngineLaunch(command_for("cpu"), model, [*vad, "-ng"], "cpu")
    if device == "cpu":
        return cpu
    try:
        with EngineProcess(command_for("vulkan"), model) as probe:
            devices = parse_vulkan_devices(probe.log_text())
    except EngineError:
        if device == "gpu":
            raise
        devices = []
    chosen = next((d for d in devices if not d.integrated), None)
    if chosen is None and device == "gpu":
        chosen = devices[0] if devices else None
        if chosen is None:
            raise EngineStartError("no Vulkan GPU was found")
    if chosen is None:
        return cpu
    return EngineLaunch(
        command_for("vulkan"), model, [*vad, "-dev", str(chosen.index)], f"vulkan: {chosen.name}"
    )
