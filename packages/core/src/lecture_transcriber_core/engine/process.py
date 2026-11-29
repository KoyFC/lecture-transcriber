"""whisper-server running as a child process on a free localhost port."""

import atexit
import ctypes
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from http import HTTPStatus
from pathlib import Path
from types import TracebackType
from typing import Self

import httpx

from lecture_transcriber_core.engine.client import InferenceOptions, Transcript, request_transcript
from lecture_transcriber_core.engine.errors import (
    EngineCrashedError,
    EngineHungError,
    EngineStartError,
)
from lecture_transcriber_core.engine.windows_job import kill_when_parent_exits

_START_ATTEMPTS = 3  # another program may grab the chosen port before the server binds it
_STOP_GRACE_S = 5.0
_LOG_TAIL_BYTES = 2000
_PR_SET_PDEATHSIG = 1


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _die_with_parent() -> None:
    """Linux: have the kernel kill the server if this process dies, even by SIGKILL."""
    ctypes.CDLL("libc.so.6").prctl(_PR_SET_PDEATHSIG, signal.SIGTERM)


class EngineProcess:
    """Starts whisper-server for one model and stops it again.

    ``command`` is the executable invocation, e.g. ``["/path/whisper-server"]``, and
    ``extra_args`` are more server arguments (``-dev``, ``--vad-model``...).
    Use it as a context manager so the model is unloaded as soon as the work is done.
    """

    def __init__(
        self,
        command: Sequence[str],
        model: Path,
        start_timeout_s: float = 120.0,
        extra_args: Sequence[str] = (),
    ) -> None:
        self._command = command
        self._model = model
        self._extra_args = extra_args
        self._start_timeout_s = start_timeout_s
        self._process: subprocess.Popen[bytes] | None = None
        self._log = tempfile.TemporaryFile()  # noqa: SIM115 - lives as long as the process
        self._port = 0

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._port}"

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.stop()

    def start(self) -> None:
        """Launch the server and wait until it has loaded the model and answers /health."""
        for attempt in range(1, _START_ATTEMPTS + 1):
            self._launch()
            try:
                self._wait_until_ready()
                return
            except EngineStartError:
                bind_failed = "couldn't bind" in self._log_tail()
                self.stop()
                if not bind_failed or attempt == _START_ATTEMPTS:
                    raise

    def stop(self) -> None:
        """Terminate the server (safe to call more than once)."""
        if self._process is None:
            return
        self._process.terminate()
        try:
            self._process.wait(_STOP_GRACE_S)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._process = None

    def transcribe(
        self,
        audio: Path | bytes,
        options: InferenceOptions = InferenceOptions(),  # noqa: B008 - frozen, safe to share
        timeout_s: float | None = None,
    ) -> Transcript:
        """Transcribe ``audio`` (a file, or a WAV in memory).

        Raises ``EngineHungError`` if the server does not answer within ``timeout_s`` and
        ``EngineCrashedError`` if it died meanwhile.
        """
        try:
            return request_transcript(self.base_url, audio, options, timeout_s)
        except httpx.TimeoutException as exc:
            raise EngineHungError(f"whisper-server did not answer in {timeout_s} s") from exc
        except httpx.TransportError as exc:
            exit_code = self._exit_code()
            if exit_code is None:
                raise
            raise EngineCrashedError(
                f"whisper-server exited with code {exit_code}:\n{self._log_tail()}"
            ) from exc

    def log_text(self) -> str:
        """Return everything the server has printed so far."""
        self._log.seek(0)
        return self._log.read().decode(errors="replace")

    def _launch(self) -> None:
        self._port = _free_port()
        address = ["--host", "127.0.0.1", "--port", str(self._port)]
        self._log.seek(0)
        self._log.truncate()
        self._process = subprocess.Popen(
            [*self._command, "-m", str(self._model), *address, *self._extra_args],
            stdout=self._log,
            stderr=subprocess.STDOUT,
            preexec_fn=_die_with_parent if sys.platform == "linux" else None,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        if sys.platform == "win32":
            kill_when_parent_exits(self._process.pid)
        atexit.register(self.stop)

    def _wait_until_ready(self) -> None:
        deadline = time.monotonic() + self._start_timeout_s
        while time.monotonic() < deadline:
            exit_code = self._exit_code()
            if exit_code is not None:
                raise EngineStartError(
                    f"whisper-server exited with code {exit_code}:\n{self._log_tail()}"
                )
            try:
                if httpx.get(f"{self.base_url}/health", timeout=1.0).status_code == HTTPStatus.OK:
                    return
            except httpx.TransportError:
                pass  # not listening yet: the model is still loading
            time.sleep(0.1)
        raise EngineStartError(f"whisper-server not ready after {self._start_timeout_s} s")

    def _exit_code(self) -> int | None:
        if self._process is None:
            return 0
        try:
            return self._process.wait(timeout=0.5)  # gives a crashing process time to be reaped
        except subprocess.TimeoutExpired:
            return None

    def _log_tail(self) -> str:
        self._log.seek(0, 2)
        self._log.seek(max(0, self._log.tell() - _LOG_TAIL_BYTES))
        return self._log.read().decode(errors="replace")
