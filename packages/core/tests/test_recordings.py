import json
from pathlib import Path

import numpy as np

from lecture_transcriber_core.audio import SAMPLE_RATE
from lecture_transcriber_core.audio.wav_writer import WavWriter
from lecture_transcriber_core.engine.client import Segment
from lecture_transcriber_core.recordings import Recording, RecordingStore


def test_a_new_recording_can_be_read_back(tmp_path: Path) -> None:
    store = RecordingStore(tmp_path)
    created = store.create("Physics 101", "mic")
    created.meta.language = "es"
    created.meta.gaps = [(1.0, 2.5)]
    created.save_meta()

    meta = store.get(created.meta.id).meta
    assert (meta.title, meta.source, meta.status, meta.language) == (
        "Physics 101",
        "mic",
        "recording",
        "es",
    )
    assert meta.gaps == [(1.0, 2.5)]
    assert not list(tmp_path.glob("*/*.tmp"))


def test_recordings_are_listed_newest_first_and_ids_never_clash(tmp_path: Path) -> None:
    store = RecordingStore(tmp_path)
    ids = [store.create(f"r{i}", "mic").meta.id for i in range(3)]
    assert len(set(ids)) == 3
    assert [r.meta.id for r in store.recordings()] == sorted(ids, reverse=True)


def test_folders_that_are_not_recordings_are_skipped(tmp_path: Path) -> None:
    store = RecordingStore(tmp_path)
    store.create("good", "mic")
    (tmp_path / "stray").mkdir()
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "recording.json").write_text("{not json")
    assert [r.meta.title for r in store.recordings()] == ["good"]
    assert RecordingStore(tmp_path / "missing").recordings() == []


def test_live_results_are_read_back_and_a_cut_last_line_is_ignored(tmp_path: Path) -> None:
    recording = RecordingStore(tmp_path).create("t", "mic")
    assert recording.transcribed_until() == 0.0
    recording.append_live(0.0, 25.0, [Segment(1.0, 4.0, "Hello.")])
    recording.append_live(25.0, 50.0, [])
    with (recording.folder / "live.jsonl").open("a") as live:
        live.write('{"start": 50.0, "end": 7')  # a crash in the middle of a write

    assert recording.live_segments() == [Segment(1.0, 4.0, "Hello.")]
    assert recording.transcribed_until() == 50.0


def test_the_final_transcript_wins_over_the_live_one(tmp_path: Path) -> None:
    recording = RecordingStore(tmp_path).create("t", "mic")
    recording.append_live(0.0, 25.0, [Segment(0.0, 1.0, "live")])
    assert recording.segments() == [Segment(0.0, 1.0, "live")]
    recording.write_transcript([Segment(0.0, 1.0, "final")])
    assert recording.segments() == [Segment(0.0, 1.0, "final")]
    assert json.loads((recording.folder / "transcript.json").read_text())["version"] == 1


def test_a_crashed_recording_is_repaired_and_queued_for_its_final_pass(tmp_path: Path) -> None:
    store = RecordingStore(tmp_path)
    crashed = store.create("crashed", "mic")
    WavWriter(crashed.wav_path).append(np.zeros(3 * SAMPLE_RATE, dtype=np.int16))  # never closed
    done = store.create("done", "mic")
    done.meta.status = "done"
    done.save_meta()
    waiting = store.create("waiting", "import")
    waiting.meta.status = "transcribing"
    waiting.save_meta()

    pending = store.repair_unfinished()

    assert sorted(r.meta.title for r in pending) == ["crashed", "waiting"]
    reloaded = Recording(crashed.folder)
    assert (reloaded.meta.status, reloaded.meta.duration_s) == ("transcribing", 3.0)


def test_a_recording_written_before_subjects_existed_has_none(tmp_path: Path) -> None:
    folder = tmp_path / "2026-01-01_000000"
    folder.mkdir()
    old = {
        "version": 1,
        "id": folder.name,
        "title": "Old",
        "created": "2026-01-01",
        "source": "mic",
    }
    (folder / "recording.json").write_text(json.dumps(old), encoding="utf-8")
    assert Recording(folder).meta.subject is None


def test_a_summary_is_none_until_written_then_replaced_whole(tmp_path: Path) -> None:
    recording = RecordingStore(tmp_path).create("Physics", "mic")
    assert recording.summary() is None
    recording.write_summary("# First")
    recording.write_summary("# Second")
    assert recording.summary() == "# Second"
    assert not list(tmp_path.glob("*/*.tmp"))
