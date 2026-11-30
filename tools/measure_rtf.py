"""Measure the real-time factor of a whisper-server build on one audio file.

    uv run python tools/measure_rtf.py audio.wav --model small --variant vulkan \\
        --server-arg=-dev --server-arg=1

The file is transcribed twice with the options of the final pass: the first run includes
warming up the device, the second does not. RTF is seconds of inference per second of audio
(lower is faster).
"""

import argparse
import time
import wave
from pathlib import Path

from lecture_transcriber_core.engine.client import InferenceOptions
from lecture_transcriber_core.engine.locate import find_whisper_server
from lecture_transcriber_core.engine.process import EngineProcess
from lecture_transcriber_core.models import VAD_MODEL, ModelStore

PREVIEW_CHARS = 300


def duration_s(audio: Path) -> float:
    with wave.open(str(audio)) as wav:
        return wav.getnframes() / wav.getframerate()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("audio", type=Path, help="a WAV file")
    parser.add_argument("--model", required=True)
    parser.add_argument("--language", default="en")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--variant", help="an installed build, e.g. cpu or vulkan")
    source.add_argument("--server", type=Path, help="path to a whisper-server binary")
    parser.add_argument("--server-arg", action="append", default=[], help="extra server argument")
    args = parser.parse_args()

    store = ModelStore.default()
    model = store.ensure_installed(args.model)
    vad = store.ensure_installed(VAD_MODEL)
    binary = args.server or find_whisper_server(args.variant)
    options = InferenceOptions(args.language, vad=True, beam_size=5, temperature_inc=0.2)
    audio_s = duration_s(args.audio)

    started = time.monotonic()
    with EngineProcess(
        [str(binary)], model, extra_args=["--vad-model", str(vad), *args.server_arg]
    ) as engine:
        print(f"load: {time.monotonic() - started:.1f} s")
        for label in ("cold", "warm"):
            started = time.monotonic()
            transcript = engine.transcribe(args.audio, options)
            elapsed = time.monotonic() - started
            print(f"RTF {label}: {elapsed / audio_s:.3f} ({elapsed:.1f} s for {audio_s:.0f} s)")
    print(transcript.text[:PREVIEW_CHARS])


if __name__ == "__main__":
    main()
