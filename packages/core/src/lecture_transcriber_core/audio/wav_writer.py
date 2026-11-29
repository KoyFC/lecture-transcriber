"""WAV files written incrementally, so a crash loses nothing and the file can be repaired."""

import struct
from pathlib import Path
from typing import BinaryIO

import numpy as np
import numpy.typing as npt

from lecture_transcriber_core.audio import SAMPLE_RATE

HEADER_SIZE = 44
_BYTES_PER_SAMPLE = 2
_HEADER_REFRESH_S = 2.0


def _header(rate: int, data_bytes: int) -> bytes:
    fmt = struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * _BYTES_PER_SAMPLE, _BYTES_PER_SAMPLE, 16)
    return (
        b"RIFF"
        + struct.pack("<I", 36 + data_bytes)
        + b"WAVEfmt "
        + fmt
        + b"data"
        + struct.pack("<I", data_bytes)
    )


def wav_bytes(samples: npt.NDArray[np.int16], rate: int = SAMPLE_RATE) -> bytes:
    """Return ``samples`` as a complete WAV file held in memory."""
    data = samples.astype("<i2").tobytes()
    return _header(rate, len(data)) + data


class WavWriter:
    """Appends audio to a WAV file and keeps its header up to date every couple of seconds.

    The file is unbuffered, so every block is handed to the operating system at once and
    survives the death of this process; only the header may be stale, which ``repair_wav`` fixes.
    """

    def __init__(self, path: Path, rate: int = SAMPLE_RATE) -> None:
        self._file: BinaryIO = path.open("wb", buffering=0)
        self._rate = rate
        self._data_bytes = 0
        self._bytes_at_refresh = 0
        self._file.write(_header(rate, 0))

    def append(self, samples: npt.NDArray[np.int16]) -> None:
        data = samples.astype("<i2").tobytes()
        self._file.write(data)
        self._data_bytes += len(data)
        if (
            self._data_bytes - self._bytes_at_refresh
            >= self._rate * _BYTES_PER_SAMPLE * _HEADER_REFRESH_S
        ):
            self._refresh_header()

    def close(self) -> None:
        if not self._file.closed:
            self._refresh_header()
            self._file.close()

    def _refresh_header(self) -> None:
        self._file.seek(0)
        self._file.write(_header(self._rate, self._data_bytes))
        self._file.seek(0, 2)
        self._bytes_at_refresh = self._data_bytes


def repair_wav(path: Path) -> float:
    """Fix the header of a WAV left behind by a crash and return its duration in seconds."""
    with path.open("r+b") as file:
        file.seek(24)
        (rate,) = struct.unpack("<I", file.read(4))
        data_bytes = (path.stat().st_size - HEADER_SIZE) // _BYTES_PER_SAMPLE * _BYTES_PER_SAMPLE
        file.seek(0)
        file.write(_header(rate, data_bytes))
        file.truncate(HEADER_SIZE + data_bytes)
    return data_bytes / _BYTES_PER_SAMPLE / rate
