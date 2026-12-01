import threading
from pathlib import Path
from typing import Any

import pytest

from lecture_transcriber_core.recordings import RecordingStore
from lecture_transcriber_core.transcription_queue import Job, State, TranscriptionQueue


SETTLE = 0.2  # the pause after a move or a release; short, to keep the tests quick


class Queue:
    """A queue whose jobs wait for ``release`` so that a test decides when each one ends."""

    def __init__(self, tmp_path: Path, newest_first: bool = False) -> None:
        self.store = RecordingStore(tmp_path)
        self.states: list[State] = []
        self.ran: list[str] = []
        self.gates: dict[str, threading.Event] = {}
        self.started = threading.Semaphore(0)
        self.queue = TranscriptionQueue(self.states.append, newest_first, settle_seconds=SETTLE)

    def add(self, title: str) -> None:
        recording = self.store.create(title, "mic")
        gate = self.gates[title] = threading.Event()

        def run() -> None:
            self.ran.append(title)
            self.started.release()
            gate.wait(5)

        self.queue.add(Job(recording, run))

    def release(self, title: str) -> None:
        self.gates[title].set()

    def wait_started(self) -> None:
        assert self.started.acquire(timeout=5)

    def wait_idle(self) -> None:
        for _ in range(500):
            if not self.queue.state()["items"]:
                return
            threading.Event().wait(0.01)
        raise AssertionError("the queue never emptied")


@pytest.fixture
def queue(tmp_path: Path) -> Queue:
    return Queue(tmp_path)


@pytest.fixture
def newest_queue(tmp_path: Path) -> Queue:
    return Queue(tmp_path, newest_first=True)


def titles(state: State) -> list[tuple[Any, Any]]:
    return [(item["title"], item["state"]) for item in state["items"]]


@pytest.mark.parametrize(
    ("newest_first", "waiting", "ran"),
    [(False, ["b", "c"], ["a", "b", "c"]), (True, ["c", "b"], ["a", "c", "b"])],
)
def test_a_new_job_goes_where_the_order_says_and_the_running_one_is_never_interrupted(
    tmp_path: Path, newest_first: bool, waiting: list[str], ran: list[str]
) -> None:
    queue = Queue(tmp_path, newest_first)
    queue.add("a")
    queue.wait_started()
    queue.add("b")
    queue.add("c")
    assert titles(queue.queue.state()) == [("a", "running"), *[(t, "waiting") for t in waiting]]

    for title in "abc":
        queue.release(title)
    queue.wait_idle()

    assert queue.ran == ran


def test_changing_the_order_only_affects_the_jobs_added_afterwards(queue: Queue) -> None:
    queue.add("a")
    queue.wait_started()
    queue.add("b")
    queue.add("c")
    queue.queue.newest_first = True
    queue.add("d")
    assert [t for t, _ in titles(queue.queue.state())] == ["a", "d", "b", "c"]

    for title in "abcd":
        queue.release(title)
    queue.wait_idle()


def test_a_recording_that_is_already_queued_or_running_cannot_be_queued_again(
    queue: Queue,
) -> None:
    queue.add("a")
    queue.wait_started()
    recording = queue.store.recordings()[0]

    with pytest.raises(ValueError, match="already waiting"):
        queue.queue.add(Job(recording, lambda: None))

    queue.release("a")
    queue.wait_idle()


def test_the_count_of_finished_jobs_restarts_when_the_queue_empties(queue: Queue) -> None:
    queue.add("a")
    queue.wait_started()
    queue.add("b")
    queue.release("a")
    queue.wait_started()
    assert queue.queue.state()["done"] == 1

    queue.release("b")
    queue.wait_idle()
    assert queue.queue.state() == {"done": 0, "items": []}
    assert queue.states[-1] == {"done": 0, "items": []}

    queue.add("c")
    queue.wait_started()
    assert queue.queue.state()["done"] == 0
    queue.release("c")
    queue.wait_idle()


def test_a_waiting_job_can_be_moved_but_the_running_one_cannot(newest_queue: Queue) -> None:
    queue = newest_queue
    for title in "abcd":
        queue.add(title)
        if title == "a":
            queue.wait_started()
    ids = {item["title"]: item["id"] for item in queue.queue.state()["items"]}
    assert [t for t, _ in titles(queue.queue.state())] == ["a", "d", "c", "b"]

    queue.queue.move(ids["b"], 0)
    assert [t for t, _ in titles(queue.queue.state())] == ["a", "b", "d", "c"]
    queue.queue.move(ids["b"], 99)
    assert [t for t, _ in titles(queue.queue.state())] == ["a", "d", "c", "b"]
    with pytest.raises(ValueError, match="waiting"):
        queue.queue.move(ids["a"], 0)

    queue.queue.move(ids["c"], 0)
    for title in "abcd":
        queue.release(title)
    queue.wait_idle()
    assert queue.ran == ["a", "c", "d", "b"]


def started_within(queue: Queue, seconds: float) -> bool:
    return queue.started.acquire(timeout=seconds)


def test_no_waiting_job_starts_while_the_queue_is_held_but_the_running_one_finishes(
    queue: Queue,
) -> None:
    queue.add("a")
    queue.wait_started()
    queue.add("b")
    queue.queue.hold()

    queue.release("a")
    assert not started_within(queue, SETTLE * 3)
    assert titles(queue.queue.state()) == [("b", "waiting")]  # a has ended, b is not running yet

    queue.queue.release()
    queue.wait_started()
    queue.release("b")
    queue.wait_idle()
    assert queue.ran == ["a", "b"]


def test_a_job_starts_only_after_the_pause_that_follows_a_release(queue: Queue) -> None:
    queue.add("a")
    queue.wait_started()
    queue.add("b")
    queue.release("a")
    queue.wait_started()  # b, free to start
    queue.add("c")
    queue.queue.hold()
    queue.release("b")
    queue.queue.release()
    assert not started_within(queue, SETTLE / 2)  # still settling
    queue.wait_started()
    queue.release("c")
    queue.wait_idle()


def test_a_move_also_pauses_the_start_of_the_next_job(queue: Queue) -> None:
    queue.add("a")
    queue.wait_started()
    queue.add("b")
    queue.add("c")
    ids = {item["title"]: item["id"] for item in queue.queue.state()["items"]}
    queue.queue.move(ids["c"], 0)
    queue.release("a")  # the pause started with the move, not when a ended
    assert not started_within(queue, SETTLE / 2)
    queue.wait_started()
    assert queue.ran == ["a", "c"]
    queue.release("c")
    queue.wait_started()
    queue.release("b")
    queue.wait_idle()
