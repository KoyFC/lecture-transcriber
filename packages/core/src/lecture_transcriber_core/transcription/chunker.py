"""Cuts a stream of audio into chunks that end in pauses, so words are not split in half."""

from dataclasses import dataclass

import numpy as np

from lecture_transcriber_core.audio import SAMPLE_RATE, Samples

_HOP_S = 0.1


@dataclass(frozen=True, slots=True)
class Chunk:
    """A range of the recording, in samples counted from its start (``end`` is exclusive)."""

    start: int
    end: int


class Chunker:
    """Splits audio fed block by block into chunks of ``min_s`` to ``max_s`` seconds.

    Each cut falls in the quietest ``window_s`` window between ``min_s`` and ``max_s``; with
    equally quiet candidates the later one wins, so the chunk is as long as possible. Only the
    samples of the chunk being built are kept.
    """

    def __init__(
        self,
        rate: int = SAMPLE_RATE,
        min_s: float = 20.0,
        max_s: float = 30.0,
        window_s: float = 0.3,
    ) -> None:
        self._min = int(min_s * rate)
        self._max = int(max_s * rate)
        self._half_window = int(window_s * rate) // 2
        self._hop = int(_HOP_S * rate)
        self._pending: list[Samples] = []
        self._pending_len = 0
        self._start = 0

    def push(self, block: Samples) -> list[Chunk]:
        """Add a block and return the chunks it completed (usually none)."""
        self._pending.append(block)
        self._pending_len += len(block)
        chunks: list[Chunk] = []
        while self._pending_len >= self._max:
            samples = np.concatenate(self._pending)
            cut = self._quietest_cut(samples)
            chunks.append(Chunk(self._start, self._start + cut))
            self._start += cut
            self._pending = [samples[cut:]]
            self._pending_len = len(samples) - cut
        return chunks

    def finish(self) -> Chunk | None:
        """Return the remaining audio as a last chunk, or None if there is none."""
        if self._pending_len == 0:
            return None
        chunk = Chunk(self._start, self._start + self._pending_len)
        self._pending, self._pending_len, self._start = [], 0, chunk.end
        return chunk

    def _quietest_cut(self, samples: Samples) -> int:
        energy_so_far = np.concatenate(
            ([0.0], np.cumsum(samples[: self._max].astype(np.float64) ** 2))
        )
        centers = np.arange(self._min, self._max - self._half_window + 1, self._hop)
        energy = (
            energy_so_far[centers + self._half_window] - energy_so_far[centers - self._half_window]
        )
        return int(centers[len(centers) - 1 - np.argmin(energy[::-1])])
