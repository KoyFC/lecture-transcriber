"""Finding out which Vulkan and CUDA devices the engine can use."""

import platform
import re
from dataclasses import dataclass
from pathlib import Path

_DEVICE_LINE = re.compile(r"^ggml_vulkan: (\d+) = (.+?) \| uma: (\d)", re.MULTILINE)
_CUDA_LINE = re.compile(r"^\s*Device (\d+): (.+?), compute capability", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class VulkanDevice:
    index: int  # what the server's ``-dev`` option takes
    name: str
    integrated: bool  # shares memory with the CPU; measured no faster than the CPU itself

    @property
    def intel(self) -> bool:
        return self.name.startswith("Intel")

    @property
    def nvidia(self) -> bool:
        return "NVIDIA" in self.name


@dataclass(frozen=True, slots=True)
class CudaDevice:
    index: int
    name: str


def parse_vulkan_devices(log: str) -> list[VulkanDevice]:
    """Read the devices from the start of a Vulkan whisper-server's log."""
    return [
        VulkanDevice(int(index), name, uma == "1") for index, name, uma in _DEVICE_LINE.findall(log)
    ]


def parse_cuda_devices(log: str) -> list[CudaDevice]:
    """Read the devices from the start of a CUDA whisper-server's log."""
    return [CudaDevice(int(index), name) for index, name in _CUDA_LINE.findall(log)]


def has_intel_cpu() -> bool:
    """Whether the processor is an Intel one, which OpenVINO can run the encoder on."""
    cpuinfo = Path("/proc/cpuinfo")
    text = cpuinfo.read_text() if cpuinfo.is_file() else platform.processor()
    return "intel" in text.lower()
