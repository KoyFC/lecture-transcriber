import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from lecture_transcriber_core.engine.errors import (
    EngineCrashedError,
    EngineNotFoundError,
    EngineStartError,
    InferenceError,
)
from lecture_transcriber_core.engine.locate import OVERRIDE_ENV, find_whisper_server
from lecture_transcriber_core.engine.process import EngineProcess
from lecture_transcriber_core.paths import DATA_DIR_ENV, engines_dir

FAKE_SERVER = [sys.executable, str(Path(__file__).with_name("fake_whisper_server.py"))]


@pytest.fixture
def audio(tmp_path: Path) -> Path:
    path = tmp_path / "clip.wav"
    path.write_bytes(b"not really audio")
    return path


def engine(tmp_path: Path, **kwargs: float) -> EngineProcess:
    return EngineProcess(FAKE_SERVER, tmp_path / "model.bin", **kwargs)


def test_starts_transcribes_and_stops(tmp_path: Path, audio: Path) -> None:
    with engine(tmp_path) as server:
        transcript = server.transcribe(audio, "en")
    assert transcript.text == "Hello world."
    assert transcript.language == "en"
    assert [(s.start, s.end, s.text) for s in transcript.segments] == [(0.0, 2.0, "Hello world.")]


def test_waits_for_a_slow_model_load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_LOAD_DELAY", "1")
    with engine(tmp_path):
        pass


def test_stop_is_idempotent(tmp_path: Path) -> None:
    server = engine(tmp_path)
    server.start()
    server.stop()
    server.stop()


def test_early_exit_reports_the_server_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_EXIT_MESSAGE", "failed to load model")
    with pytest.raises(EngineStartError, match="failed to load model"):
        engine(tmp_path).start()


def test_start_timeout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_LOAD_DELAY", "30")
    with pytest.raises(EngineStartError, match="not ready"):
        engine(tmp_path, start_timeout_s=1).start()


def test_retries_with_another_port_when_binding_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = tmp_path / "failures"
    counter.write_text("2")
    monkeypatch.setenv("FAKE_FAIL_BIND_TIMES_FILE", str(counter))
    with engine(tmp_path):
        pass
    assert counter.read_text() == "0"


def test_gives_up_after_repeated_bind_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = tmp_path / "failures"
    counter.write_text("99")
    monkeypatch.setenv("FAKE_FAIL_BIND_TIMES_FILE", str(counter))
    with pytest.raises(EngineStartError, match="couldn't bind"):
        engine(tmp_path).start()


def test_crash_during_a_request_is_reported(
    tmp_path: Path, audio: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CRASH_ON_INFERENCE", "1")
    with engine(tmp_path) as server, pytest.raises(EngineCrashedError):
        server.transcribe(audio)


def test_engine_error_response_becomes_inference_error(
    tmp_path: Path, audio: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_INFERENCE_ERROR", "1")
    with engine(tmp_path) as server, pytest.raises(InferenceError, match="failed to read audio"):
        server.transcribe(audio)


@pytest.mark.skipif(sys.platform != "linux", reason="parent-death signal is Linux only")
def test_server_dies_with_its_parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pid_file = tmp_path / "server.pid"
    monkeypatch.setenv("FAKE_PID_FILE", str(pid_file))
    parent_code = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "from lecture_transcriber_core.engine.process import EngineProcess\n"
        "EngineProcess(sys.argv[1:], Path('model.bin')).start()\n"
        "time.sleep(60)\n"
    )
    parent = subprocess.Popen([sys.executable, "-c", parent_code, *FAKE_SERVER])
    deadline = time.monotonic() + 10
    while not pid_file.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    server_pid = int(pid_file.read_text())
    os.kill(parent.pid, signal.SIGKILL)
    parent.wait()
    for _ in range(50):
        try:
            os.kill(server_pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    pytest.fail("the server outlived its parent")


def test_find_whisper_server_uses_the_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = tmp_path / "custom-server"
    binary.touch()
    monkeypatch.setenv(OVERRIDE_ENV, str(binary))
    assert find_whisper_server("cpu") == binary


def test_find_whisper_server_looks_in_the_data_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(OVERRIDE_ENV, raising=False)
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path))
    installed = engines_dir() / "vulkan"
    installed.mkdir(parents=True)
    exe = installed / ("whisper-server.exe" if sys.platform == "win32" else "whisper-server")
    exe.touch()
    assert find_whisper_server("vulkan") == exe


def test_missing_binary_explains_how_to_fix_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(OVERRIDE_ENV, raising=False)
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path))
    with pytest.raises(EngineNotFoundError, match=OVERRIDE_ENV):
        find_whisper_server("cuda")
