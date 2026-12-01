"""The transcriptions waiting for their turn: one runs at a time, in the order the user chose."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from lecture_transcriber_core.recordings import Recording

State = dict[str, Any]
"""What ``TranscriptionQueue`` reports: ``done`` jobs finished since it last was empty, and the
``items`` still to do, the running one first and then the waiting ones in the order they run."""


@dataclass(frozen=True, slots=True)
class Job:
    recording: Recording
    run: Callable[[], None]  # reports its own failures


class TranscriptionQueue:
    """Runs jobs one after another on a thread of its own.

    A job that has started is never interrupted. A job that is added goes after the waiting ones,
    or before them if ``newest_first``; that only decides where it starts, the waiting ones can
    still be moved. While the queue is held, and for ``settle_seconds`` after it is released or a
    job is moved, no waiting job starts, so that the order does not change under the user's hand.
    ``on_change`` gets the new state, with the queue locked, each time a job is added, starts or
    ends.
    """

    def __init__(
        self,
        on_change: Callable[[State], None],
        newest_first: bool = False,
        settle_seconds: float = 2.0,
    ) -> None:
        self._on_change = on_change
        self.newest_first = newest_first
        self._settle_seconds = settle_seconds
        self._lock = threading.Condition()
        self._held = False
        self._not_before = 0.0  # no job starts before this time (``time.monotonic``)
        self._waiting: list[Job] = []  # the next job to run is the last
        self._running: Job | None = None
        self._finished = 0
        self._worker_alive = False

    def add(self, job: Job) -> None:
        """Queue ``job``; raises ``ValueError`` if its recording is already queued or running."""
        with self._lock:
            queued = [*self._waiting, *([self._running] if self._running else [])]
            if any(j.recording.meta.id == job.recording.meta.id for j in queued):
                raise ValueError(f"{job.recording.meta.title} is already waiting to be transcribed")
            if self.newest_first:
                self._waiting.append(job)
            else:
                self._waiting.insert(0, job)
            if not self._worker_alive:
                self._worker_alive = True
                threading.Thread(target=self._work, daemon=True).start()
            self._on_change(self._state())

    def move(self, recording_id: str, position: int) -> None:
        """Put a waiting recording at ``position`` among the waiting ones (0 runs next).

        Raises ``ValueError`` if it is not waiting: the running one cannot be moved.
        """
        with self._lock:
            order = self._waiting[::-1]  # next to run first
            index = next(
                (i for i, j in enumerate(order) if j.recording.meta.id == recording_id), -1
            )
            if index < 0:
                raise ValueError("only a recording that is waiting can be moved")
            order.insert(max(0, min(position, len(order) - 1)), order.pop(index))
            self._waiting = order[::-1]
            self._settle()
            self._on_change(self._state())

    def hold(self) -> None:
        """Stop waiting jobs from starting until ``release``; a running job is not interrupted."""
        with self._lock:
            self._held = True

    def release(self) -> None:
        """Let waiting jobs start again, after ``settle_seconds``."""
        with self._lock:
            self._held = False
            self._settle()
            self._lock.notify_all()

    def _settle(self) -> None:
        self._not_before = time.monotonic() + self._settle_seconds

    def _wait_time(self) -> float | None:
        """How long a waiting job must still wait to start: ``None`` while held, 0 if it may."""
        return None if self._held else max(0.0, self._not_before - time.monotonic())

    def remove(self, recording_id: str) -> None:
        """Take a waiting recording out of the queue; ``ValueError`` if it is not waiting."""
        with self._lock:
            index = next(
                (i for i, j in enumerate(self._waiting) if j.recording.meta.id == recording_id), -1
            )
            if index < 0:
                raise ValueError("only a recording that is waiting can be taken out")
            del self._waiting[index]
            self._on_change(self._state())

    def state(self) -> State:
        with self._lock:
            return self._state()

    def _state(self) -> State:
        jobs = [(self._running, "running")] if self._running else []
        jobs += [(job, "waiting") for job in reversed(self._waiting)]
        items = [
            {"id": job.recording.meta.id, "title": job.recording.meta.title, "state": state}
            for job, state in jobs
        ]
        return {"done": self._finished, "items": items}

    def _work(self) -> None:
        while True:
            with self._lock:
                if self._waiting and self._wait_time() != 0 and self._running:
                    self._running = None  # the one that ended is no longer running
                    self._on_change(self._state())
                while self._waiting and self._wait_time() != 0:
                    self._lock.wait(self._wait_time())
                if not self._waiting:
                    self._running, self._finished, self._worker_alive = None, 0, False
                    self._on_change(self._state())
                    return
                job = self._running = self._waiting.pop()
                self._on_change(self._state())
            job.run()
            with self._lock:
                self._finished += 1
