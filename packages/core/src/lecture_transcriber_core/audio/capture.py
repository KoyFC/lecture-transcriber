"""Sources of audio: the microphone, and a WAV file played back like a microphone."""

import queue
import time
import wave
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from lecture_transcriber_core.audio import BLOCK_SAMPLES, SAMPLE_RATE, Samples

GapCallback = Callable[[float, float], None]
"""Called with (start_s, end_s) of audio that could not be captured and was replaced by silence."""

_RETRY_DELAY_S = 1.0


class AudioSource(Protocol):
    def blocks(self) -> Iterator[Samples]:
        """Yield blocks of about 100 ms until the source ends or is closed."""
        ...

    def close(self) -> None: ...


@dataclass(frozen=True, slots=True)
class Microphone:
    name: str
    is_default: bool


def _sounddevice() -> Any:
    import sounddevice  # pyright: ignore[reportMissingTypeStubs]

    return sounddevice


def list_microphones() -> list[Microphone]:
    """List the input devices of the default host API (one entry per physical device)."""
    sd = _sounddevice()
    host = sd.query_hostapis(sd.default.hostapi)
    return [
        Microphone(device["name"], index == host["default_input_device"])
        for index in host["devices"]
        if (device := sd.query_devices(index))["max_input_channels"] > 0
    ]


def _input_index(name: str | None) -> int | None:
    """Return the device index for ``name``, or None (the default input) if it is not found."""
    if name is None:
        return None
    sd = _sounddevice()
    host = sd.query_hostapis(sd.default.hostapi)
    for index in host["devices"]:
        device = sd.query_devices(index)
        if device["name"] == name and device["max_input_channels"] > 0:
            return index
    return None


class MicSource:
    """Records from a microphone and keeps going if the device disappears.

    The audio callback only queues data. When the stream dies, the source tries the chosen
    device and then the default one until one opens, and replaces the missing time with silence
    so that positions in the recording still match the clock.
    """

    def __init__(self, device: str | None = None, on_gap: GapCallback | None = None) -> None:
        self._device = device
        self._on_gap = on_gap
        self._queue: queue.Queue[bytes] = queue.Queue()
        self._closed = False
        self._delivered = 0  # samples handed out so far
        self._started = time.monotonic()
        self._stream: Any = self._open(_input_index(device))

    def blocks(self) -> Iterator[Samples]:
        while not self._closed:
            try:
                data = self._queue.get(timeout=_RETRY_DELAY_S)
            except queue.Empty:
                if not self._stream.active:
                    yield from self._recover()
                continue
            self._delivered += len(data) // 2
            yield np.frombuffer(data, dtype=np.int16)

    def close(self) -> None:
        self._closed = True
        self._stream.close()

    def switch(self, device: str | None) -> None:
        """Record from another device from now on, without a gap. If it cannot be opened, the
        current one keeps going and the error is raised."""
        stream = self._open(_input_index(device))
        old, self._stream, self._device = self._stream, stream, device
        old.close()

    def _open(self, index: int | None) -> Any:
        stream = _sounddevice().RawInputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=BLOCK_SAMPLES,
            device=index,
            callback=self._on_audio,
        )
        stream.start()
        return stream

    def _on_audio(self, indata: Any, frames: int, time_info: Any, status: Any) -> None:
        self._queue.put(bytes(indata))

    def _recover(self) -> Iterator[Samples]:
        lost_from = self._delivered / SAMPLE_RATE
        self._stream.close()
        while not self._closed:
            for index in (_input_index(self._device), None):
                try:
                    self._stream = self._open(index)
                except Exception:
                    continue
                yield from self._fill_gap(lost_from)
                return
            time.sleep(_RETRY_DELAY_S)

    def _fill_gap(self, lost_from: float) -> Iterator[Samples]:
        missing = int((time.monotonic() - self._started) * SAMPLE_RATE) - self._delivered
        if missing <= 0:
            return
        if self._on_gap:
            self._on_gap(lost_from, lost_from + missing / SAMPLE_RATE)
        for start in range(0, missing, BLOCK_SAMPLES):
            size = min(BLOCK_SAMPLES, missing - start)
            self._delivered += size
            yield np.zeros(size, dtype=np.int16)


class FileSource:
    """Plays a WAV file as if it were being recorded, ``speed`` times faster than real time."""

    def __init__(self, path: Path, speed: float = 1.0) -> None:
        self._path = path
        self._speed = speed
        self._closed = False

    def blocks(self) -> Iterator[Samples]:
        with wave.open(str(self._path)) as wav:
            while not self._closed and (data := wav.readframes(BLOCK_SAMPLES)):
                yield np.frombuffer(data, dtype=np.int16)
                time.sleep(BLOCK_SAMPLES / SAMPLE_RATE / self._speed)

    def close(self) -> None:
        self._closed = True
