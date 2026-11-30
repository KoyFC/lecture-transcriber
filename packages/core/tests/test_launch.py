import sys
from pathlib import Path

import pytest

from lecture_transcriber_core.engine.devices import (
    CudaDevice,
    VulkanDevice,
    parse_cuda_devices,
    parse_vulkan_devices,
)
from lecture_transcriber_core.engine.errors import EngineStartError
from lecture_transcriber_core.engine.launch import prepare_engine

DATA = Path(__file__).parent / "data"
FAKE_SERVER = [sys.executable, str(Path(__file__).with_name("fake_whisper_server.py"))]
MODEL, VAD = Path("model.bin"), Path("vad.bin")


def _command_for(variant: str) -> list[str]:
    return [*FAKE_SERVER, f"--build-{variant}"]


def _prepare(device: str) -> tuple[list[str], str]:
    launch = prepare_engine(device, MODEL, VAD, _command_for)
    return launch.extra_args, launch.description


def test_the_real_device_list_is_parsed() -> None:
    devices = parse_vulkan_devices((DATA / "vulkan_devices.log").read_text())
    assert devices == [
        VulkanDevice(0, "Intel(R) UHD Graphics (TGL GT1) (Intel open-source Mesa driver)", True),
        VulkanDevice(1, "NVIDIA GeForce RTX 3060 Laptop GPU (NVIDIA)", False),
    ]


def test_a_log_without_devices_gives_an_empty_list() -> None:
    assert parse_vulkan_devices("whisper_init: no GPU found\n") == []
    assert parse_cuda_devices("whisper_init: no GPU found\n") == []


def test_intel_devices_are_recognized_by_name() -> None:
    devices = parse_vulkan_devices((DATA / "vulkan_devices.log").read_text())
    assert [d.intel for d in devices] == [True, False]


def test_the_real_cuda_device_list_is_parsed() -> None:
    devices = parse_cuda_devices((DATA / "cuda_devices.log").read_text())
    assert devices == [CudaDevice(0, "NVIDIA GeForce RTX 3060 Laptop GPU")]


def test_cpu_is_forced_without_looking_for_gpus() -> None:
    assert _prepare("cpu") == (["--vad-model", "vad.bin", "-ng"], "cpu")


def test_auto_picks_the_discrete_gpu(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_PRINT_FILE", str(DATA / "vulkan_devices.log"))
    args, description = _prepare("auto")
    assert args == ["--vad-model", "vad.bin", "-dev", "1"]
    assert description == "vulkan: NVIDIA GeForce RTX 3060 Laptop GPU (NVIDIA)"


def test_auto_prefers_the_cpu_over_an_integrated_gpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    only_igpu = tmp_path / "log"
    only_igpu.write_text("ggml_vulkan: 0 = Intel(R) UHD Graphics (Mesa) | uma: 1 | fp16: 1\n")
    monkeypatch.setenv("FAKE_PRINT_FILE", str(only_igpu))
    assert _prepare("auto") == (["--vad-model", "vad.bin", "-ng"], "cpu")
    assert _prepare("gpu")[0][-2:] == ["-dev", "0"]  # asking for a GPU explicitly uses it


def test_auto_falls_back_to_the_cpu_when_vulkan_does_not_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FAKE_EXIT_MESSAGE", "vulkan loader not found")
    assert _prepare("auto") == (["--vad-model", "vad.bin", "-ng"], "cpu")


def test_gpu_does_not_hide_a_vulkan_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_EXIT_MESSAGE", "vulkan loader not found")
    with pytest.raises(EngineStartError, match="vulkan loader"):
        _prepare("gpu")


def test_gpu_fails_when_there_is_no_gpu() -> None:
    with pytest.raises(EngineStartError, match="no Vulkan GPU"):
        _prepare("gpu")
