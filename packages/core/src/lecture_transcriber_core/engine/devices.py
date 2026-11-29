"""Finding out which Vulkan devices the engine can use."""

import re
from dataclasses import dataclass

_DEVICE_LINE = re.compile(r"^ggml_vulkan: (\d+) = (.+?) \| uma: (\d)", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class VulkanDevice:
    index: int  # what the server's ``-dev`` option takes
    name: str
    integrated: bool  # shares memory with the CPU; measured no faster than the CPU itself


def parse_vulkan_devices(log: str) -> list[VulkanDevice]:
    """Read the devices from the start of a Vulkan whisper-server's log."""
    return [
        VulkanDevice(int(index), name, uma == "1") for index, name, uma in _DEVICE_LINE.findall(log)
    ]
