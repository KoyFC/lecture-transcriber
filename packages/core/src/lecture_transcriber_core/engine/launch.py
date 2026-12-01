"""Choosing how to run the engine: on a GPU or on the CPU."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from lecture_transcriber_core.engine.devices import (
    VulkanDevice,
    has_intel_cpu,
    parse_vulkan_devices,
)
from lecture_transcriber_core.engine.errors import EngineError, EngineStartError
from lecture_transcriber_core.engine.process import EngineProcess

DEVICES = ("auto", "gpu", "igpu", "cpu")
OPTIONAL_VARIANTS = ("openvino",)  # downloaded on request, not with the first run


@dataclass(frozen=True, slots=True)
class EngineLaunch:
    """Everything needed to start the engine, and a description of where it will run."""

    command: list[str]
    model: Path
    extra_args: list[str]
    description: str

    def make(self) -> EngineProcess:
        return EngineProcess(self.command, self.model, extra_args=self.extra_args)


def probe_log(command: list[str], model: Path) -> str:
    """Start the engine just long enough to read the device list it prints."""
    with EngineProcess(command, model) as probe:
        return probe.log_text()


def _try_openvino(
    command_for: Callable[[str], list[str]],
    model: Path,
    vad: list[str],
    target: str,
) -> EngineLaunch | None:
    """Run the encoder on ``target`` ("GPU" or "CPU") if the build and the encoder that goes
    with the model are there."""
    encoder = model.with_name(f"{model.stem}-encoder-openvino.xml")
    if not encoder.is_file():
        return None
    try:
        command = command_for("openvino")
    except EngineError:
        return None
    return EngineLaunch(command, model, [*vad, "-oved", target], f"openvino: {target}")


def _vulkan_launch(
    command_for: Callable[[str], list[str]], model: Path, vad: list[str], device: VulkanDevice
) -> EngineLaunch:
    return EngineLaunch(
        command_for("vulkan"), model, [*vad, "-dev", str(device.index)], f"vulkan: {device.name}"
    )


def prepare_engine(
    device: str,
    model: Path,
    vad_model: Path,
    command_for: Callable[[str], list[str]],
) -> EngineLaunch:
    """Decide where to run the engine.

    ``device`` is "cpu"; "gpu", which needs a discrete Vulkan GPU; "igpu", which needs an
    integrated one (OpenVINO on it if it is an Intel GPU and OpenVINO is installed, else Vulkan);
    or "auto", which uses a discrete GPU if there is one and else the CPU, with OpenVINO if that is
    an Intel one. The integrated GPU is only used when asked for: an Intel one was seen to hang
    the whole desktop under OpenVINO. ``command_for`` returns the command line of the build of a
    variant, and raises an EngineError if the optional one (openvino) is not installed.
    """
    vad = ["--vad-model", str(vad_model)]
    cpu = EngineLaunch(command_for("cpu"), model, [*vad, "-ng"], "cpu")
    if device == "cpu":
        return cpu
    try:
        devices = parse_vulkan_devices(probe_log(command_for("vulkan"), model))
    except EngineError:
        if device != "auto":
            raise
        devices = []
    if device == "igpu":
        return _integrated_launch(command_for, model, vad, devices)
    if discrete := next((d for d in devices if not d.integrated), None):
        return _vulkan_launch(command_for, model, vad, discrete)
    if device == "gpu":
        raise EngineStartError("no discrete Vulkan GPU was found")
    if has_intel_cpu() and (openvino := _try_openvino(command_for, model, vad, "CPU")):
        return openvino
    return cpu


def _integrated_launch(
    command_for: Callable[[str], list[str]],
    model: Path,
    vad: list[str],
    devices: list[VulkanDevice],
) -> EngineLaunch:
    integrated = next((d for d in devices if d.integrated), None)
    if integrated is None:
        raise EngineStartError("no integrated Vulkan GPU was found")
    if integrated.intel and (openvino := _try_openvino(command_for, model, vad, "GPU")):
        return openvino
    return _vulkan_launch(command_for, model, vad, integrated)
