"""Importing an audio or video file as a recording."""

from pathlib import Path

from lecture_transcriber_core.audio.media import decode_to_wav
from lecture_transcriber_core.recorder import EventCallback
from lecture_transcriber_core.recordings import Recording


def import_audio(source: Path, recording: Recording, on_event: EventCallback) -> None:
    """Convert ``source`` into the recording's WAV, leaving it ready for the final pass."""

    def report(done: float, total: float) -> None:
        on_event(
            {
                "event": "progress",
                "id": recording.meta.id,
                "stage": "decode",
                "done": done,
                "total": total,
            }
        )

    meta = recording.meta
    meta.duration_s = decode_to_wav(source, recording.wav_path, report)
    meta.status = "transcribing"
    recording.save_meta()
