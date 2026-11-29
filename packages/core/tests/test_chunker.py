from itertools import pairwise

import numpy as np

from lecture_transcriber_core.audio import BLOCK_SAMPLES, SAMPLE_RATE, Samples
from lecture_transcriber_core.transcription.chunker import Chunk, Chunker


def _loud(seconds: float, seed: int = 0) -> Samples:
    rng = np.random.default_rng(seed)
    return rng.integers(-8000, 8000, int(seconds * SAMPLE_RATE)).astype(np.int16)


def _chunks_of(audio: Samples) -> list[Chunk]:
    chunker = Chunker()
    chunks: list[Chunk] = []
    for start in range(0, len(audio), BLOCK_SAMPLES):
        chunks += chunker.push(audio[start : start + BLOCK_SAMPLES])
    if tail := chunker.finish():
        chunks.append(tail)
    return chunks


def test_chunks_are_contiguous_and_cover_everything() -> None:
    audio = _loud(95.3)
    chunks = _chunks_of(audio)
    assert chunks[0].start == 0
    assert chunks[-1].end == len(audio)
    assert all(a.end == b.start for a, b in pairwise(chunks))
    for chunk in chunks[:-1]:
        assert 20 * SAMPLE_RATE <= chunk.end - chunk.start <= 30 * SAMPLE_RATE


def test_cut_falls_in_a_pause() -> None:
    audio = _loud(60)
    audio[int(25.2 * SAMPLE_RATE) : int(25.8 * SAMPLE_RATE)] = 0
    first = _chunks_of(audio)[0]
    assert 25.2 * SAMPLE_RATE <= first.end <= 25.8 * SAMPLE_RATE


def test_without_a_pause_the_chunk_is_as_long_as_possible() -> None:
    steady = np.tile(np.array([5000, -5000], dtype=np.int16), 65 * SAMPLE_RATE // 2)
    first = _chunks_of(steady)[0]
    assert 29.5 * SAMPLE_RATE <= first.end <= 30 * SAMPLE_RATE


def test_a_short_recording_is_a_single_chunk() -> None:
    audio = _loud(7.5)
    assert _chunks_of(audio) == [Chunk(0, len(audio))]


def test_finish_with_nothing_pending_returns_none() -> None:
    chunker = Chunker()
    assert chunker.finish() is None
