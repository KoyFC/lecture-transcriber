# PyAV's stubs leave add_stream, encode and mux partly untyped.
# pyright: reportUnknownMemberType=false
"""Reading any audio or video file, and storing recordings compactly as Opus."""

import wave
from collections.abc import Callable, Iterator
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
from av.error import FFmpegError

from lecture_transcriber_core.audio import BLOCK_SAMPLES, SAMPLE_RATE, Samples
from lecture_transcriber_core.audio.wav_writer import WavWriter

OPUS_BITS_PER_SECOND = 32_000
ProgressCallback = Callable[[float, float], None]
"""Called with (seconds_done, seconds_total)."""

_DURATION_TOLERANCE_S = 0.1


def _samples(frame: av.AudioFrame) -> Samples:
    """Return the samples of a frame in the packed 16-bit mono format the resampler produces."""
    return np.asarray(frame.to_ndarray(), dtype=np.int16).reshape(-1)


def decode_to_wav(
    source: Path, destination: Path, progress: ProgressCallback | None = None
) -> float:
    """Convert the first audio track of ``source`` to a 16 kHz mono WAV; return its seconds.

    Works for any audio file and for video files (the picture is ignored). Raises
    ``ValueError`` if the file has no audio.
    """
    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    writer = WavWriter(destination)
    samples = 0
    try:
        with av.open(str(source)) as container:
            if not container.streams.audio:
                raise ValueError(f"{source.name} has no audio")
            total_s = (container.duration or 0) / av.time_base
            for frame in container.decode(audio=0):
                for converted in resampler.resample(frame):
                    block = _samples(converted)
                    writer.append(block)
                    samples += len(block)
                if progress and total_s:
                    progress(min(samples / SAMPLE_RATE, total_s), total_s)
            for converted in resampler.resample(None):
                block = _samples(converted)
                writer.append(block)
                samples += len(block)
    finally:
        writer.close()
    return samples / SAMPLE_RATE


def _wav_blocks(wav_path: Path) -> Iterator[Samples]:
    with wave.open(str(wav_path)) as wav:
        while data := wav.readframes(BLOCK_SAMPLES):
            yield np.frombuffer(data, dtype=np.int16)


def encode_opus(wav_path: Path, destination: Path) -> None:
    """Compress a 16 kHz mono WAV to Opus (an Ogg file)."""
    with av.open(str(destination), "w", format="ogg") as output:
        stream = output.add_stream("libopus", rate=SAMPLE_RATE)
        stream.layout = "mono"
        stream.bit_rate = OPUS_BITS_PER_SECOND
        position = 0
        for block in _wav_blocks(wav_path):
            frame = av.AudioFrame.from_ndarray(block.reshape(1, -1), format="s16", layout="mono")
            frame.sample_rate = SAMPLE_RATE
            frame.pts, frame.time_base = position, Fraction(1, SAMPLE_RATE)
            position += len(block)
            output.mux(stream.encode(frame))
        output.mux(stream.encode(None))


def decoded_seconds(path: Path) -> float:
    """Return the length of an audio file by decoding all of it (container metadata can lie)."""
    samples, rate = 0, SAMPLE_RATE
    with av.open(str(path)) as container:
        for frame in container.decode(audio=0):
            samples += frame.samples
            rate = frame.sample_rate
    return samples / rate if samples else 0.0


def compress_to_opus(wav_path: Path, opus_path: Path) -> bool:
    """Replace ``wav_path`` by an Opus file; return False, leaving the WAV, if that failed.

    The WAV is deleted only after the Opus file has been decoded and has the same length.
    """
    expected_s = decoded_seconds(wav_path)
    try:
        encode_opus(wav_path, opus_path)
        if abs(decoded_seconds(opus_path) - expected_s) > _DURATION_TOLERANCE_S:
            raise ValueError("the Opus file does not have the length of the recording")
    except (FFmpegError, ValueError, OSError):
        opus_path.unlink(missing_ok=True)
        return False
    wav_path.unlink()
    return True
