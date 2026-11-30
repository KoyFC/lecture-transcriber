"""Finding out which Vulkan devices the engine can use."""

import platform
import re
from dataclasses import dataclass
from pathlib import Path

_DEVICE_LINE = re.compile(r"^ggml_vulkan: (\d+) = (.+?) \| uma: (\d)", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class VulkanDevice:
    index: int  # what the server's ``-dev`` option takes
    name: str
    integrated: bool  # shares memory with the CPU; measured no faster than the CPU itself

    @property
    def intel(self) -> bool:
        return self.name.startswith("Intel")


def parse_vulkan_devices(log: str) -> list[VulkanDevice]:
    """Read the devices from the start of a Vulkan whisper-server's log."""
    return [
        VulkanDevice(int(index), name, uma == "1") for index, name, uma in _DEVICE_LINE.findall(log)
    ]


def has_intel_cpu() -> bool:
    """Whether the processor is an Intel one, which OpenVINO can run the encoder on."""
    cpuinfo = Path("/proc/cpuinfo")
    text = cpuinfo.read_text() if cpuinfo.is_file() else platform.processor()
    return "intel" in text.lower()
