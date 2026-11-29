"""Long-run test: plays a WAV through the whole pipeline and checks that nothing is lost.

    uv run python tools/soak.py audio.wav --out DIR --model small --speed 8 \\
        --silent 2440-2740,5518-5818 --kill-engine-at 30,75 --hang-engine-at 50

The recording is fed like a microphone (``--speed`` times faster than real time), transcribed
live and then polished by the final pass, with the real engine. ``--kill-engine-at`` and
``--hang-engine-at`` list audio minutes at which the engine is killed or frozen. ``--silent``
lists second ranges (``start-end``) known to hold no speech. Memory use is sampled into
``DIR/memory.csv``. Exits with 1 if any check fails.
"""

import argparse
import csv
import threading
import time
import wave
from itertools import pairwise
from pathlib import Path
from typing import Any

import psutil

from lecture_transcriber_core.audio import BLOCK_SAMPLES, SAMPLE_RATE
from lecture_transcriber_core.audio.capture import FileSource
from lecture_transcriber_core.audio.wav_writer import HEADER_SIZE
from lecture_transcriber_core.engine.launch import DEVICES, EngineLaunch, prepare_engine
from lecture_transcriber_core.engines import ensure_whisper_server
from lecture_transcriber_core.models import VAD_MODEL, ModelStore
from lecture_transcriber_core.recorder import LiveRecording, final_pass
from lecture_transcriber_core.recordings import Recording, RecordingStore

SAMPLE_EVERY_S = 10.0


def minutes(text: str) -> list[float]:
    return [float(part) for part in text.split(",") if part]


def ranges(text: str) -> list[tuple[float, float]]:
    return [(float(a), float(b)) for a, b in (part.split("-") for part in text.split(",") if part)]


def engine_processes() -> list[psutil.Process]:
    children = psutil.Process().children(recursive=True)
    return [p for p in children if "whisper-server" in p.name()]


def sample_memory(recording: Recording, writer: Any, stop: threading.Event) -> None:
    me = psutil.Process()
    while not stop.wait(SAMPLE_EVERY_S):
        wav = recording.wav_path
        audio_s = max(0, wav.stat().st_size - HEADER_SIZE) / 2 / SAMPLE_RATE if wav.exists() else 0
        engine_mb = sum(p.memory_info().rss for p in engine_processes()) / 1e6
        writer.writerow([round(audio_s), round(me.memory_info().rss / 1e6, 1), round(engine_mb, 1)])


def inject_failures(
    recording: Recording, kills: list[float], hangs: list[float], stop: threading.Event
) -> None:
    pending = [(m * 60, "kill") for m in kills] + [(m * 60, "hang") for m in hangs]
    while pending and not stop.wait(1.0):
        wav = recording.wav_path
        audio_s = max(0, wav.stat().st_size - HEADER_SIZE) / 2 / SAMPLE_RATE if wav.exists() else 0
        for when, kind in [p for p in pending if p[0] <= audio_s]:
            pending.remove((when, kind))
            for process in engine_processes():
                print(f"[{audio_s / 60:.1f} min] {kind} engine {process.pid}", flush=True)
                process.kill() if kind == "kill" else process.suspend()


def saved_audio_matches(original: Path, saved: Path) -> bool:
    with wave.open(str(original)) as a, wave.open(str(saved)) as b:
        if a.getnframes() != b.getnframes():
            return False
        while block := a.readframes(BLOCK_SAMPLES * 100):
            if block != b.readframes(BLOCK_SAMPLES * 100):
                return False
    return True


def live_is_complete(recording: Recording) -> bool:
    entries = recording._live_entries()
    contiguous = all(a["end"] == b["start"] for a, b in pairwise(entries))
    return bool(entries) and entries[0]["start"] == 0 and contiguous


def words_error_rate(reference: str, hypothesis: str) -> float:
    ref, hyp = reference.lower().split(), hypothesis.lower().split()
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        previous, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (r != h))
    return row[-1] / max(1, len(ref))


def make_launch(model_name: str, device: str) -> EngineLaunch:
    store = ModelStore.default()
    return prepare_engine(
        device,
        store.ensure_installed(model_name),
        store.ensure_installed(VAD_MODEL),
        lambda variant: [str(ensure_whisper_server(variant))],
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("audio", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", default="small")
    parser.add_argument("--language", default="en")
    parser.add_argument("--device", choices=DEVICES, default="auto")
    parser.add_argument("--speed", type=float, default=8.0)
    parser.add_argument("--silent", default="")
    parser.add_argument("--kill-engine-at", default="")
    parser.add_argument("--hang-engine-at", default="")
    args = parser.parse_args()

    launch = make_launch(args.model, args.device)
    print("engine:", launch.description, flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    recording = RecordingStore(args.out / "recordings").create("soak", "mic")
    events: list[dict[str, Any]] = []
    live = LiveRecording(
        FileSource(args.audio, args.speed), recording, launch.make, args.language, events.append
    )

    stop = threading.Event()
    with (args.out / "memory.csv").open("w", newline="") as memory_file:
        writer = csv.writer(memory_file)
        writer.writerow(["audio_s", "daemon_mb", "engine_mb"])
        threads = [
            threading.Thread(target=sample_memory, args=(recording, writer, stop), daemon=True),
            threading.Thread(
                target=inject_failures,
                args=(recording, minutes(args.kill_engine_at), minutes(args.hang_engine_at), stop),
                daemon=True,
            ),
        ]
        for thread in threads:
            thread.start()
        started = time.monotonic()
        live.start()
        live.wait()
        live.stop(drain=True)
        print(f"live pass done after {time.monotonic() - started:.0f} s", flush=True)
        audio_ok = saved_audio_matches(args.audio, recording.wav_path)
        live_ok = live_is_complete(recording)
        live_text = " ".join(s.text for s in recording.live_segments())
        final_pass(recording, launch.make, args.language, events.append)
        stop.set()

    final = recording.segments()
    final_text = " ".join(s.text for s in final)
    silent = ranges(args.silent)
    leaks = [s for s in final if any(a - 1 < s.end and s.start < b + 1 for a, b in silent)]
    rows = list(csv.DictReader((args.out / "memory.csv").open()))
    daemon = [float(r["daemon_mb"]) for r in rows if float(r["audio_s"]) >= 600]
    growth = max(daemon) - daemon[0] if daemon else 0.0
    restarts = sum(e.get("state") == "restarted" for e in events)
    injected = len(minutes(args.kill_engine_at)) + len(minutes(args.hang_engine_at))
    checks = {
        "audio saved sample for sample": audio_ok,
        "live results contiguous": live_ok,
        "no text in silent ranges": not leaks,
        "daemon memory growth under 20 MB": growth < 20,
        "every injected failure caused a restart": restarts >= injected,
        "recording finished as done": Recording(recording.folder).meta.status == "done",
    }
    print(f"duration {recording.meta.duration_s / 60:.1f} min, {len(final)} final segments")
    print(f"live vs final word difference: {words_error_rate(final_text, live_text):.1%}")
    first_mb = daemon[0] if daemon else 0
    print(f"daemon memory (after minute 10): first {first_mb} MB, growth {growth:.1f} MB")
    print(f"restarts: {restarts} (injected {injected}), segments in silent ranges: {len(leaks)}")
    for name, ok in checks.items():
        print(("PASS " if ok else "FAIL ") + name)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
