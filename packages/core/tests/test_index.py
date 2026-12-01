import os
import random
import sqlite3
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from lecture_transcriber_core.engine.client import Segment
from lecture_transcriber_core.index import Index
from lecture_transcriber_core.recordings import Recording, RecordingStore


@pytest.fixture
def store(tmp_path: Path) -> RecordingStore:
    return RecordingStore(tmp_path / "recordings")


@pytest.fixture
def index(tmp_path: Path) -> Iterator[Index]:
    index = Index(tmp_path / "index.sqlite3")
    yield index
    index.close()


def _recording(store: RecordingStore, *texts: str, title: str = "Lecture") -> Recording:
    recording = store.create(title, "mic")
    recording.write_transcript([Segment(i * 5.0, i * 5.0 + 4, t) for i, t in enumerate(texts)])
    return recording


def _words(index: Index, query: str, subject: str | None = None) -> list[str]:
    return [hit.text for hit in index.search(query, subject)]


def test_the_list_comes_from_the_folders_newest_first(store: RecordingStore, index: Index) -> None:
    first = _recording(store, "uno", title="First")
    second = _recording(store, "dos", title="Second")
    index.sync(store)
    assert [m.id for m in index.recordings()] == [second.meta.id, first.meta.id]
    assert index.recordings()[0].title == "Second"


def test_the_list_keeps_every_field_of_the_description(store: RecordingStore, index: Index) -> None:
    recording = store.create("Physics", "import")
    recording.meta.duration_s = 61.5
    recording.meta.status = "done"
    recording.meta.subject = "s1"
    recording.save_meta()
    index.sync(store)
    [meta] = index.recordings()
    assert (meta.title, meta.source, meta.status, meta.duration_s, meta.subject) == (
        "Physics",
        "import",
        "done",
        61.5,
        "s1",
    )
    assert meta.created == recording.meta.created


def test_a_rebuilt_index_is_the_same_as_the_one_it_replaces(
    store: RecordingStore, tmp_path: Path
) -> None:
    _recording(store, "La fotosíntesis ocurre en los cloroplastos", "Otra frase")
    path = tmp_path / "index.sqlite3"
    first = Index(path)
    first.sync(store)
    before = (first.recordings(), first.search("cloroplastos"))
    first.close()
    path.unlink()
    second = Index(path)
    second.sync(store)
    assert (second.recordings(), second.search("cloroplastos")) == before
    second.close()


@pytest.mark.parametrize("damage", ["garbage", "other version"])
def test_a_damaged_or_old_index_is_made_again(
    store: RecordingStore, tmp_path: Path, damage: str
) -> None:
    _recording(store, "hola mundo")
    path = tmp_path / "index.sqlite3"
    if damage == "garbage":
        path.write_bytes(b"this is not a database" * 100)
    else:
        db = sqlite3.connect(path)
        db.execute("PRAGMA user_version = 99")
        db.close()
    index = Index(path)
    index.sync(store)
    assert len(_words(index, "hola")) == 1
    index.close()


def test_sync_reads_only_what_changed(
    store: RecordingStore, index: Index, monkeypatch: pytest.MonkeyPatch
) -> None:
    _recording(store, "uno")
    changing = _recording(store, "dos")
    index.sync(store)
    written: list[str] = []
    write = Index._write
    monkeypatch.setattr(
        Index, "_write", lambda self, db, r: (written.append(r.meta.id), write(self, db, r))
    )
    index.sync(store)
    assert written == []

    changing.write_transcript([Segment(0, 1, "tres")])
    stamp = time.time() + 10
    os.utime(changing.transcript_path, (stamp, stamp))
    index.sync(store)
    assert written == [changing.meta.id]
    assert _words(index, "tres") != []
    assert _words(index, "dos") == []


def test_a_changed_description_is_noticed(store: RecordingStore, index: Index) -> None:
    recording = _recording(store, "uno")
    index.sync(store)
    recording.meta.title = "Renamed"
    recording.save_meta()
    stamp = time.time() + 10
    os.utime(recording.folder / "recording.json", (stamp, stamp))
    index.sync(store)
    assert index.recordings()[0].title == "Renamed"


def test_a_deleted_folder_leaves_the_index(store: RecordingStore, index: Index) -> None:
    gone = _recording(store, "palabra")
    index.sync(store)
    for file in gone.folder.iterdir():
        file.unlink()
    gone.folder.rmdir()
    index.sync(store)
    assert index.recordings() == []
    assert _words(index, "palabra") == []


def test_a_folder_without_a_description_is_ignored(store: RecordingStore, index: Index) -> None:
    (store._root / "stray").mkdir(parents=True)
    index.sync(store)
    assert index.recordings() == []


def test_the_live_text_is_indexed_until_the_final_one_exists(
    store: RecordingStore, index: Index
) -> None:
    recording = store.create("Live", "mic")
    recording.append_live(0, 30, [Segment(0, 4, "texto provisional")])
    index.update(recording)
    assert len(_words(index, "provisional")) == 1
    recording.write_transcript([Segment(0, 4, "texto definitivo")])
    index.update(recording)
    assert _words(index, "provisional") == []
    assert len(_words(index, "definitivo")) == 1


def test_search_ignores_case_and_accents_and_completes_words(
    store: RecordingStore, index: Index
) -> None:
    _recording(store, "Las Células se dividen", "otra cosa")
    index.sync(store)
    assert _words(index, "celulas") == ["Las \x02Células\x03 se dividen"]
    assert len(_words(index, "CÉLU")) == 1


def test_search_needs_every_word_and_returns_the_moment(
    store: RecordingStore, index: Index
) -> None:
    _recording(store, "uno", "perro grande", "perro pequeño")
    index.sync(store)
    hits = index.search("perro peque")
    assert [(h.start, h.end) for h in hits] == [(10.0, 14.0)]
    assert index.search("perro gato") == []


@pytest.mark.parametrize("query", ['"', "C++", "-x", "AND", "*", "a OR", "(", "", "   "])
def test_odd_queries_never_fail(store: RecordingStore, index: Index, query: str) -> None:
    _recording(store, "AND OR NOT C++ x")
    index.sync(store)
    index.search(query)


def test_search_can_be_limited_to_a_subject(store: RecordingStore, index: Index) -> None:
    mine = _recording(store, "gato")
    mine.meta.subject = "s1"
    mine.save_meta()
    free = _recording(store, "gato")
    index.sync(store)
    assert len(index.search("gato")) == 2
    assert [h.recording_id for h in index.search("gato", unassigned=True)] == [free.meta.id]
    assert [m.id for m in index.recordings(unassigned=True)] == [free.meta.id]
    assert [h.recording_id for h in index.search("gato", "s1")] == [mine.meta.id]
    assert index.ids_with_subject("s1") == [mine.meta.id]
    assert [m.id for m in index.recordings("s1")] == [mine.meta.id]


def test_fifty_two_hour_lectures_are_indexed_and_searched(
    store: RecordingStore, index: Index
) -> None:
    rng = random.Random(0)
    vocabulary = [f"palabra{n}" for n in range(200)]
    rare = None
    for number in range(50):
        texts = [" ".join(rng.choices(vocabulary, k=12)) for _ in range(1400)]
        if number == 17:
            texts[700] += " fotosíntesis"
        recording = _recording(store, *texts, title=f"Lecture {number}")
        rare = recording.meta.id if number == 17 else rare

    started = time.perf_counter()
    index.sync(store)
    assert time.perf_counter() - started < 30
    count = index._db.execute("SELECT count(*) FROM segments").fetchone()[0]
    assert count == 70_000

    started = time.perf_counter()
    hits = index.search("fotosintesis")
    assert time.perf_counter() - started < 1
    assert [h.recording_id for h in hits] == [rare]
    assert hits[0].start == 3500.0
