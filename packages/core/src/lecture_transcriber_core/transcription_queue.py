"""The transcriptions waiting for their turn: one runs at a time, in the order the user chose."""

import threading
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
    still be moved. ``on_change`` gets the new state, with the queue locked, each time a job is
    added, starts or ends.
    """

    def __init__(self, on_change: Callable[[State], None], newest_first: bool = False) -> None:
        self._on_change = on_change
        self.newest_first = newest_first
        self._lock = threading.Lock()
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
            self._on_change(self._state())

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
                if not self._waiting:
                    self._running, self._finished, self._worker_alive = None, 0, False
                    self._on_change(self._state())
                    return
                job = self._running = self._waiting.pop()
                self._on_change(self._state())
            job.run()
            with self._lock:
                self._finished += 1
