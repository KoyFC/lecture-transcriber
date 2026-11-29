import sys
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from lecture_transcriber_core.engine.process import EngineProcess
from lecture_transcriber_core.importer import import_audio
from lecture_transcriber_core.recorder import final_pass
from lecture_transcriber_core.recordings import Recording, RecordingStore

FAKE_SERVER = [sys.executable, str(Path(__file__).with_name("fake_whisper_server.py"))]
JFK = Path(__file__).parent / "data" / "jfk.wav"


def test_an_imported_file_is_decoded_transcribed_and_compressed(tmp_path: Path) -> None:
    recording = RecordingStore(tmp_path).create("Imported", "import")
    events: list[dict[str, Any]] = []

    import_audio(JFK, recording, events.append)

    assert recording.meta.status == "transcribing"
    assert recording.meta.duration_s == pytest.approx(11, abs=0.5)
    assert any(e["event"] == "progress" and e["stage"] == "decode" for e in events)

    final_pass(
        recording, partial(EngineProcess, FAKE_SERVER, tmp_path / "m.bin"), "en", events.append
    )

    saved = Recording(recording.folder)
    assert saved.meta.status == "done"
    assert [s.text for s in saved.segments()] == ["Hello world."]
    assert saved.opus_path.exists()
    assert not saved.wav_path.exists()
