"""A rebuildable SQLite index of the recordings: their list and a full-text search.

The recording folders are the source of truth; the index is a cache that can be deleted and is
rebuilt by ``sync``. Each recording is stamped with the modification time and size of the files it
was read from, so ``sync`` only reads what changed.
"""

import sqlite3
import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from lecture_transcriber_core.recordings import META_FILE, Recording, RecordingMeta, RecordingStore

_SCHEMA_VERSION = 1
_MAX_HITS = 100
_MARK_START, _MARK_END = "\x02", "\x03"

_SCHEMA = """
CREATE TABLE recordings (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, created TEXT NOT NULL, duration_s REAL NOT NULL,
    status TEXT NOT NULL, source TEXT NOT NULL, subject TEXT,
    meta_stamp TEXT NOT NULL, text_stamp TEXT NOT NULL);
CREATE VIRTUAL TABLE segments USING fts5(
    text, recording_id UNINDEXED, start UNINDEXED, end UNINDEXED,
    tokenize='unicode61 remove_diacritics 2');
"""


@dataclass(slots=True)
class SearchHit:
    """A segment that matches a search; ``text`` has the matched words between \\x02 and \\x03."""

    recording_id: str
    start: float
    end: float
    text: str


def _stamp(path: Path) -> str:
    try:
        stat = path.stat()
    except FileNotFoundError:
        return ""
    return f"{stat.st_mtime_ns}:{stat.st_size}"


def _stamps(recording: Recording) -> tuple[str, str]:
    """Return the stamps of the description and of the transcript the text is read from."""
    text = recording.transcript_path
    return _stamp(recording.folder / META_FILE), _stamp(
        text if text.exists() else recording.live_path
    )


def _match(query: str) -> str:
    """Turn what the user typed into an FTS5 query: every word is quoted, completed and required."""
    return " ".join('"' + word.replace('"', '""') + '"*' for word in query.split())


class Index:
    """The index file; it is deleted and created again if it is damaged or from another version."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._db = self._open()
        except sqlite3.DatabaseError:
            path.unlink(missing_ok=True)
            self._db = self._open()

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self._path, check_same_thread=False)
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                with db:
                    db.executescript(_SCHEMA)
                    db.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
            elif version != _SCHEMA_VERSION:
                raise sqlite3.DatabaseError("the index is from another version")
            db.execute("SELECT count(*) FROM recordings").fetchone()
        except sqlite3.DatabaseError:
            db.close()
            raise
        return db

    @contextmanager
    def _transaction(self) -> Generator[sqlite3.Connection]:
        with self._lock, self._db:
            yield self._db

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def sync(self, store: RecordingStore) -> None:
        """Bring the index up to date with the folders: read what changed, forget what is gone."""
        with self._transaction() as db:
            known = {
                row[0]: (row[1], row[2])
                for row in db.execute("SELECT id, meta_stamp, text_stamp FROM recordings")
            }
            on_disk = store.recordings()
            for recording in on_disk:
                if known.get(recording.meta.id) != _stamps(recording):
                    self._write(db, recording)
            gone = known.keys() - {recording.meta.id for recording in on_disk}
            for recording_id in gone:
                self._forget(db, recording_id)

    def update(self, recording: Recording) -> None:
        with self._transaction() as db:
            self._write(db, recording)

    def remove(self, recording_id: str) -> None:
        with self._transaction() as db:
            self._forget(db, recording_id)

    @staticmethod
    def _forget(db: sqlite3.Connection, recording_id: str) -> None:
        db.execute("DELETE FROM segments WHERE recording_id = ?", (recording_id,))
        db.execute("DELETE FROM recordings WHERE id = ?", (recording_id,))

    def _write(self, db: sqlite3.Connection, recording: Recording) -> None:
        meta = recording.meta
        self._forget(db, meta.id)
        db.execute(
            "INSERT INTO recordings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                meta.id,
                meta.title,
                meta.created,
                meta.duration_s,
                meta.status,
                meta.source,
                meta.subject,
                *_stamps(recording),
            ),
        )
        db.executemany(
            "INSERT INTO segments (text, recording_id, start, end) VALUES (?, ?, ?, ?)",
            [(s.text, meta.id, s.start, s.end) for s in recording.segments()],
        )

    def recordings(
        self, subject: str | None = None, unassigned: bool = False
    ) -> list[RecordingMeta]:
        """Return the recordings, newest first, only those of one subject or without any."""
        query = "SELECT id, title, created, duration_s, status, source, subject FROM recordings"
        arguments: tuple[str, ...] = ()
        if subject is not None:
            query, arguments = query + " WHERE subject = ?", (subject,)
        elif unassigned:
            query += " WHERE subject IS NULL"
        with self._lock:
            rows = self._db.execute(query + " ORDER BY id DESC", arguments).fetchall()
        return [
            RecordingMeta(
                id=id_,
                title=title,
                created=created,
                source=source,
                status=status,
                duration_s=duration_s,
                subject=subject_id,
            )
            for id_, title, created, duration_s, status, source, subject_id in rows
        ]

    def ids_with_subject(self, subject: str) -> list[str]:
        with self._lock:
            rows = self._db.execute("SELECT id FROM recordings WHERE subject = ?", (subject,))
            return [row[0] for row in rows]

    def search(
        self, query: str, subject: str | None = None, unassigned: bool = False
    ) -> list[SearchHit]:
        """Return the segments that contain every word of ``query``; the last one may be partial."""
        if not query.split():
            return []
        sql = (
            "SELECT s.recording_id, s.start, s.end, highlight(segments, 0, ?, ?) "
            "FROM segments s JOIN recordings r ON r.id = s.recording_id "
            "WHERE segments MATCH ?"
        )
        arguments: list[str] = [_MARK_START, _MARK_END, _match(query)]
        if subject is not None:
            sql, arguments = sql + " AND r.subject = ?", [*arguments, subject]
        elif unassigned:
            sql += " AND r.subject IS NULL"
        with self._lock:
            rows = self._db.execute(
                sql + f" ORDER BY bm25(segments) LIMIT {_MAX_HITS}", arguments
            ).fetchall()
        return [SearchHit(*row) for row in rows]
