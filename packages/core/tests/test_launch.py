import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from lecture_transcriber_core.engine.devices import VulkanDevice, parse_vulkan_devices
from lecture_transcriber_core.engine.errors import EngineNotFoundError, EngineStartError
from lecture_transcriber_core.engine.launch import prepare_engine

DATA = Path(__file__).parent / "data"
FAKE_SERVER = [sys.executable, str(Path(__file__).with_name("fake_whisper_server.py"))]
MODEL, VAD = Path("model.bin"), Path("vad.bin")


def _command_for(variant: str) -> list[str]:
    return [*FAKE_SERVER, f"--build-{variant}"]


def _prepare(
    device: str, command_for: Callable[[str], list[str]] = _command_for, model: Path = MODEL
) -> tuple[list[str], str]:
    launch = prepare_engine(device, model, VAD, command_for)
    return launch.extra_args, launch.description


def _only_installed(*variants: str) -> Callable[[str], list[str]]:
    def command_for(variant: str) -> list[str]:
        if variant not in variants:
            raise EngineNotFoundError(variant)
        return _command_for(variant)

    return command_for


def _model_with_encoder(tmp_path: Path) -> Path:
    model = tmp_path / "ggml-small.bin"
    (tmp_path / "ggml-small-encoder-openvino.xml").write_text("<net/>")
    return model


def test_the_real_device_list_is_parsed() -> None:
    devices = parse_vulkan_devices((DATA / "vulkan_devices.log").read_text())
    assert devices == [
        VulkanDevice(0, "Intel(R) UHD Graphics (TGL GT1) (Intel open-source Mesa driver)", True),
        VulkanDevice(1, "NVIDIA GeForce RTX 3060 Laptop GPU (NVIDIA)", False),
    ]


def test_a_log_without_devices_gives_an_empty_list() -> None:
    assert parse_vulkan_devices("whisper_init: no GPU found\n") == []


def test_intel_devices_are_recognized_by_name() -> None:
    devices = parse_vulkan_devices((DATA / "vulkan_devices.log").read_text())
    assert [d.intel for d in devices] == [True, False]


def test_cpu_is_forced_without_looking_for_gpus() -> None:
    assert _prepare("cpu") == (["--vad-model", "vad.bin", "-ng"], "cpu")


def test_auto_picks_the_discrete_gpu(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_PRINT_FILE", str(DATA / "vulkan_devices.log"))
    args, description = _prepare("auto")
    assert args == ["--vad-model", "vad.bin", "-dev", "1"]
    assert description == "vulkan: NVIDIA GeForce RTX 3060 Laptop GPU (NVIDIA)"


def _only_igpu(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    log = tmp_path / "log"
    log.write_text(f"ggml_vulkan: 0 = {name} | uma: 1 | fp16: 1\n")
    monkeypatch.setenv("FAKE_PRINT_FILE", str(log))


def test_only_igpu_mode_uses_an_integrated_gpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _only_igpu(tmp_path, monkeypatch, "AMD Radeon Graphics (RADV)")
    assert _prepare("auto") == (["--vad-model", "vad.bin", "-ng"], "cpu")
    with pytest.raises(EngineStartError, match="no discrete"):
        _prepare("gpu")
    assert _prepare("igpu")[0][-2:] == ["-dev", "0"]


def test_igpu_needs_an_integrated_gpu(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_PRINT_FILE", str(DATA / "vulkan_devices.log"))
    assert _prepare("igpu")[1].startswith("vulkan: Intel")  # the UHD in the log
    monkeypatch.setenv("FAKE_PRINT_FILE", str(DATA / "no_devices.log"))
    with pytest.raises(EngineStartError, match="no integrated"):
        _prepare("igpu")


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
    with pytest.raises(EngineStartError, match="no discrete Vulkan GPU"):
        _prepare("gpu")


def test_an_intel_igpu_runs_the_encoder_with_openvino_only_when_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _only_igpu(tmp_path, monkeypatch, "Intel(R) Arc(TM) Graphics")
    monkeypatch.setattr("lecture_transcriber_core.engine.launch.has_intel_cpu", lambda: False)
    command_for = _only_installed("cpu", "vulkan", "openvino")
    model = _model_with_encoder(tmp_path)
    assert _prepare("igpu", command_for, model) == (
        ["--vad-model", "vad.bin", "-oved", "GPU"],
        "openvino: GPU",
    )
    assert _prepare("auto", command_for, model)[1] == "cpu"
    assert _prepare("igpu", _only_installed("cpu", "vulkan"), model)[1].startswith("vulkan: Intel")


def test_an_intel_cpu_runs_the_encoder_with_openvino_when_there_is_no_gpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("lecture_transcriber_core.engine.launch.has_intel_cpu", lambda: True)
    command_for = _only_installed("cpu", "vulkan", "openvino")
    assert _prepare("auto", command_for, _model_with_encoder(tmp_path))[1] == "openvino: CPU"


def test_openvino_needs_its_build_and_the_encoder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("lecture_transcriber_core.engine.launch.has_intel_cpu", lambda: True)
    with_encoder = _model_with_encoder(tmp_path)
    assert _prepare("auto", _only_installed("cpu", "vulkan"), with_encoder)[1] == "cpu"
    assert _prepare("auto", _only_installed("cpu", "vulkan", "openvino"), MODEL)[1] == "cpu"
