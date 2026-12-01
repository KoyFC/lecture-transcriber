import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from lecture_transcriber_core.audio import BLOCK_SAMPLES, SAMPLE_RATE, capture
from lecture_transcriber_core.audio.capture import FileSource, MicSource
from lecture_transcriber_core.audio.wav_writer import HEADER_SIZE, WavWriter, repair_wav, wav_bytes


def _ramp(seconds: float) -> np.ndarray:
    return (np.arange(int(seconds * SAMPLE_RATE)) % 30000).astype(np.int16)


def _write_wav(path: Path, samples: np.ndarray) -> None:
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(samples.tobytes())


def _read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, SAMPLE_RATE)
        return np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)


def test_writer_produces_a_readable_wav(tmp_path: Path) -> None:
    samples = _ramp(5)
    writer = WavWriter(tmp_path / "a.wav")
    for start in range(0, len(samples), BLOCK_SAMPLES):
        writer.append(samples[start : start + BLOCK_SAMPLES])
    writer.close()
    assert np.array_equal(_read_wav(tmp_path / "a.wav"), samples)


def test_a_crashed_recording_is_repaired(tmp_path: Path) -> None:
    samples = _ramp(1)  # under the header refresh interval: the header still says "empty"
    path = tmp_path / "crashed.wav"
    writer = WavWriter(path)
    writer.append(samples)  # never closed, as if the process was killed
    with path.open("ab") as file:
        file.write(b"\x01")  # half a sample left by an interrupted write
    assert len(_read_wav(path)) == 0

    assert repair_wav(path) == 1.0
    assert np.array_equal(_read_wav(path), samples)
    assert path.stat().st_size == HEADER_SIZE + len(samples) * 2
    writer.close()


def test_wav_bytes_is_a_complete_wav(tmp_path: Path) -> None:
    samples = _ramp(0.5)
    (tmp_path / "b.wav").write_bytes(wav_bytes(samples))
    assert np.array_equal(_read_wav(tmp_path / "b.wav"), samples)


def test_file_source_delivers_every_sample_in_order(tmp_path: Path) -> None:
    samples = _ramp(2.55)  # not a whole number of blocks
    _write_wav(tmp_path / "c.wav", samples)
    blocks = list(FileSource(tmp_path / "c.wav", speed=1000).blocks())
    assert all(len(block) <= BLOCK_SAMPLES for block in blocks)
    assert np.array_equal(np.concatenate(blocks), samples)


class _Stream:
    def __init__(self, device: int | None, callback: object) -> None:
        self.device, self.closed = device, False
        self.callback = callback

    def start(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


def test_a_microphone_switches_device_without_stopping(monkeypatch: pytest.MonkeyPatch) -> None:
    streams: list[_Stream] = []

    def raw_input_stream(device: int | None, callback: object, **_: object) -> _Stream:
        streams.append(_Stream(device, callback))
        return streams[-1]

    sounddevice = SimpleNamespace(RawInputStream=raw_input_stream)
    monkeypatch.setattr(capture, "_sounddevice", lambda: sounddevice)
    monkeypatch.setattr(capture, "_input_index", lambda name: {"USB": 3}.get(name or ""))
    source = MicSource()
    source.switch("USB")
    assert [s.device for s in streams] == [None, 3]
    assert streams[0].closed
    assert not streams[1].closed
    streams[1].callback(b"\x01\x00" * 4, 4, None, None)  # type: ignore[operator]
    assert next(source.blocks()).tolist() == [1, 1, 1, 1]
    source.close()
