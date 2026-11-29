import wave
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import pytest

from lecture_transcriber_core.audio import SAMPLE_RATE
from lecture_transcriber_core.audio.media import (
    compress_to_opus,
    decode_to_wav,
    decoded_seconds,
    encode_opus,
)
from lecture_transcriber_core.audio.wav_writer import wav_bytes


def _tone(seconds: float, rate: int) -> np.ndarray:
    t = np.arange(int(seconds * rate)) / rate
    return (8000 * np.sin(2 * np.pi * 440 * t)).astype(np.int16)


def _write_stereo_aac(path: Path, seconds: float, rate: int = 44100) -> None:
    """Make a file in a format nothing like our own: stereo AAC at 44.1 kHz in an MP4."""
    tone = _tone(seconds, rate)
    with av.open(str(path), "w") as output:
        stream = output.add_stream("aac", rate=rate)
        stream.layout = "stereo"
        for start in range(0, len(tone), 1024):
            block = np.repeat(tone[start : start + 1024].reshape(1, -1), 2, axis=0).T.reshape(1, -1)
            frame = av.AudioFrame.from_ndarray(block, format="s16", layout="stereo")
            frame.sample_rate = rate
            frame.pts, frame.time_base = start, Fraction(1, rate)
            output.mux(stream.encode(frame))
        output.mux(stream.encode(None))


def _write_wav(path: Path, seconds: float) -> None:
    path.write_bytes(wav_bytes(_tone(seconds, SAMPLE_RATE)))


def test_any_audio_file_becomes_a_16khz_mono_wav(tmp_path: Path) -> None:
    source = tmp_path / "lecture.m4a"
    _write_stereo_aac(source, 3.0)
    progress: list[tuple[float, float]] = []

    seconds = decode_to_wav(
        source, tmp_path / "out.wav", lambda done, total: progress.append((done, total))
    )

    assert seconds == pytest.approx(3.0, abs=0.1)
    with wave.open(str(tmp_path / "out.wav")) as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, SAMPLE_RATE)
        assert wav.getnframes() / SAMPLE_RATE == pytest.approx(seconds)
    assert progress
    assert progress[-1][0] <= progress[-1][1]


def test_a_file_without_audio_is_refused(tmp_path: Path) -> None:
    video = tmp_path / "silent.mp4"
    with av.open(str(video), "w") as output:
        stream = output.add_stream("mpeg4", rate=10)
        stream.width, stream.height, stream.pix_fmt = 64, 64, "yuv420p"
        frame = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), dtype=np.uint8), format="rgb24")
        output.mux(stream.encode(frame))
        output.mux(stream.encode(None))
    with pytest.raises(ValueError, match="no audio"):
        decode_to_wav(video, tmp_path / "out.wav")


def test_opus_keeps_the_length_and_is_smaller(tmp_path: Path) -> None:
    wav, opus = tmp_path / "a.wav", tmp_path / "a.opus"
    _write_wav(wav, 20.0)
    encode_opus(wav, opus)
    assert decoded_seconds(opus) == pytest.approx(20.0, abs=0.1)
    assert opus.stat().st_size < wav.stat().st_size / 4


def test_the_wav_is_deleted_only_after_the_opus_checks_out(tmp_path: Path) -> None:
    wav, opus = tmp_path / "a.wav", tmp_path / "a.opus"
    _write_wav(wav, 5.0)
    assert compress_to_opus(wav, opus)
    assert opus.exists()
    assert not wav.exists()


def test_a_failed_compression_keeps_the_wav(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wav, opus = tmp_path / "a.wav", tmp_path / "a.opus"
    _write_wav(wav, 5.0)
    monkeypatch.setattr(
        "lecture_transcriber_core.audio.media.decoded_seconds",
        lambda path: 99.0 if path == opus else 5.0,
    )
    assert not compress_to_opus(wav, opus)
    assert wav.exists()
    assert not opus.exists()
