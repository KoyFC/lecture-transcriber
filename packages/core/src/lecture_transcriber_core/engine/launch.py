"""Choosing how to run the engine: on a GPU or on the CPU."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from lecture_transcriber_core.engine.devices import (
    VulkanDevice,
    has_intel_cpu,
    parse_cuda_devices,
    parse_vulkan_devices,
)
from lecture_transcriber_core.engine.errors import EngineError, EngineStartError
from lecture_transcriber_core.engine.process import EngineProcess

DEVICES = ("auto", "gpu", "cpu")
OPTIONAL_VARIANTS = ("cuda", "openvino")  # downloaded on request, not with the first run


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


def _try_cuda(
    command_for: Callable[[str], list[str]], model: Path, vad: list[str]
) -> EngineLaunch | None:
    try:
        command = command_for("cuda")
        devices = parse_cuda_devices(probe_log(command, model))
    except EngineError:  # not installed, or no NVIDIA driver that can run it
        return None
    return EngineLaunch(command, model, vad, f"cuda: {devices[0].name}") if devices else None


def _try_openvino(
    command_for: Callable[[str], list[str]],
    model: Path,
    vad: list[str],
    vulkan_devices: list[VulkanDevice],
) -> EngineLaunch | None:
    """Run the encoder on an Intel GPU, or else on an Intel CPU, if the build and the encoder
    that goes with the model are there."""
    encoder = model.with_name(f"{model.stem}-encoder-openvino.xml")
    on_gpu = any(d.intel for d in vulkan_devices)
    if not encoder.is_file() or not (on_gpu or has_intel_cpu()):
        return None
    try:
        command = command_for("openvino")
    except EngineError:
        return None
    target = "GPU" if on_gpu else "CPU"
    return EngineLaunch(command, model, [*vad, "-oved", target], f"openvino: {target}")


def prepare_engine(
    device: str,
    model: Path,
    vad_model: Path,
    command_for: Callable[[str], list[str]],
) -> EngineLaunch:
    """Decide where to run the engine.

    ``device`` is "cpu"; "gpu", which uses the first of these that works and fails if none does;
    or "auto", which does the same but runs on the CPU if only an integrated GPU is left. In
    order: CUDA, a discrete Vulkan GPU, OpenVINO on an Intel GPU or CPU, any Vulkan GPU.
    ``command_for`` returns the command line of the build of a variant, and raises an
    EngineError if an optional one (cuda, openvino) is not installed.
    """
    vad = ["--vad-model", str(vad_model)]
    cpu = EngineLaunch(command_for("cpu"), model, [*vad, "-ng"], "cpu")
    if device == "cpu":
        return cpu
    if cuda := _try_cuda(command_for, model, vad):
        return cuda
    try:
        devices = parse_vulkan_devices(probe_log(command_for("vulkan"), model))
    except EngineError:
        if device == "gpu":
            raise
        devices = []
    chosen = next((d for d in devices if not d.integrated), None)
    if chosen is None:
        if openvino := _try_openvino(command_for, model, vad, devices):
            return openvino
        if device == "auto":
            return cpu
        if not devices:
            raise EngineStartError("no Vulkan GPU was found")
        chosen = devices[0]
    return EngineLaunch(
        command_for("vulkan"), model, [*vad, "-dev", str(chosen.index)], f"vulkan: {chosen.name}"
    )
