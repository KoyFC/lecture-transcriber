"""Command line entry point of the core package."""

import argparse
import contextlib
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from av.error import FFmpegError

from lecture_transcriber_core import __version__
from lecture_transcriber_core.audio.capture import FileSource
from lecture_transcriber_core.download import DownloadError
from lecture_transcriber_core.engine.client import InferenceOptions
from lecture_transcriber_core.engine.errors import EngineError
from lecture_transcriber_core.engine.launch import (
    DEVICES,
    OPTIONAL_VARIANTS,
    EngineLaunch,
    prepare_engine,
)
from lecture_transcriber_core.engine.locate import find_whisper_server
from lecture_transcriber_core.engine.process import EngineProcess
from lecture_transcriber_core.engines import ensure_whisper_server
from lecture_transcriber_core.export import FORMATS, render
from lecture_transcriber_core.importer import import_audio
from lecture_transcriber_core.models import VAD_MODEL, ModelStore, UnknownModelError
from lecture_transcriber_core.recorder import LiveRecording, final_pass, open_microphone
from lecture_transcriber_core.recordings import Recording, RecordingStore
from lecture_transcriber_core.remote_file import VerificationError

USER_ERRORS = (
    UnknownModelError,
    DownloadError,
    VerificationError,
    EngineError,
    OSError,
    ValueError,
    FFmpegError,
)


def _progress(done: int, total: int) -> None:
    end = "\n" if done == total else "\r"
    print(f"{done / 1e6:8.1f} / {total / 1e6:.1f} MB", end=end, file=sys.stderr, flush=True)


def _models_list(_: argparse.Namespace) -> None:
    store = ModelStore.default()
    for spec in store.specs():
        state = "installed" if store.is_installed(spec) else "not installed"
        print(f"{spec.name:16} {spec.remote.size / 1e6:9.1f} MB  {state}")


def _models_download(args: argparse.Namespace) -> None:
    print(ModelStore.default().ensure_installed(args.name, _progress))


def _engines_install(args: argparse.Namespace) -> None:
    print(ensure_whisper_server(args.variant, _progress))


def _transcribe(args: argparse.Namespace) -> None:
    model = ModelStore.default().ensure_installed(args.model, _progress)
    binary = find_whisper_server(args.variant)
    with EngineProcess([str(binary)], model) as engine:
        print(engine.transcribe(args.audio, InferenceOptions(args.language)).text)


def _print_event(event: dict[str, Any]) -> None:
    match event["event"]:
        case "segment" if not event["final"]:
            minutes, seconds = divmod(int(event["start"]), 60)
            print(f"[{minutes:02d}:{seconds:02d}] {event['text']}", file=sys.stderr, flush=True)
        case "progress":
            print(f"\rfinal pass {event['done'] / event['total']:4.0%}", end="", file=sys.stderr)
        case "engine" | "error":
            print(f"{event['event']}: {event.get('state') or event['message']}", file=sys.stderr)
        case _:
            pass


def _command_for(variant: str) -> list[str]:
    """Download the common builds; use the optional ones (cuda, openvino) only if installed."""
    if variant in OPTIONAL_VARIANTS:
        return [str(find_whisper_server(variant))]
    return [str(ensure_whisper_server(variant, _progress))]


def _engine_launch(model_name: str, device: str) -> EngineLaunch:
    store = ModelStore.default()
    model = store.ensure_installed(model_name, _progress)
    vad_model = store.ensure_installed(VAD_MODEL, _progress)
    return prepare_engine(device, model, vad_model, _command_for)


def _new_recording(args: argparse.Namespace, source: str, launch: EngineLaunch) -> Recording:
    recording = RecordingStore.default().create(args.title, source)
    meta = recording.meta
    meta.language, meta.model, meta.device = args.language, args.model, launch.description
    recording.save_meta()
    return recording


def _print_transcript(recording: Recording) -> None:
    print(file=sys.stderr)
    print(" ".join(segment.text for segment in recording.segments()))


def _export(args: argparse.Namespace) -> None:
    text = render(RecordingStore.default().get(args.id), args.format)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


def _import(args: argparse.Namespace) -> None:
    launch = _engine_launch(args.model, args.device)
    recording = _new_recording(args, "import", launch)
    import_audio(args.file, recording, _print_event)
    final_pass(recording, launch.make, args.language, _print_event)
    _print_transcript(recording)


def _record(args: argparse.Namespace) -> None:
    launch = _engine_launch(args.model, args.device)
    recording = _new_recording(args, "mic", launch)
    if args.input:
        source = FileSource(args.input, args.speed)
    else:
        source = open_microphone(recording, args.microphone)
    live = LiveRecording(source, recording, launch.make, args.language, _print_event)
    live.start()
    with contextlib.suppress(KeyboardInterrupt):  # Ctrl+C is how a recording is ended
        live.wait(args.seconds)
    live.stop(drain=args.input is not None)
    final_pass(recording, launch.make, args.language, _print_event)
    _print_transcript(recording)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(prog="lecture-transcriber-core")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True)

    models = commands.add_parser("models", help="manage Whisper models").add_subparsers(
        required=True
    )
    models.add_parser("list", help="list catalog models").set_defaults(run=_models_list)
    download = models.add_parser("download", help="download and verify a model")
    download.add_argument("name")
    download.set_defaults(run=_models_download)

    engines = commands.add_parser("engines", help="manage whisper-server builds").add_subparsers(
        required=True
    )
    install = engines.add_parser("install", help="download and unpack a whisper-server build")
    install.add_argument("--variant", choices=["cpu", "vulkan"], default="cpu")
    install.set_defaults(run=_engines_install)

    transcribe = commands.add_parser("transcribe", help="transcribe an audio file")
    transcribe.add_argument("audio", type=Path)
    transcribe.add_argument("--model", required=True, help="catalog model name, e.g. tiny.en")
    transcribe.add_argument("--variant", choices=["cpu", "vulkan", "cuda"], default="cpu")
    transcribe.add_argument("--language", default="auto", help='language code, or "auto"')
    transcribe.set_defaults(run=_transcribe)

    export = commands.add_parser("export", help="write a recording's transcript to a file")
    export.add_argument("id", help="recording id, as in its folder name")
    export.add_argument("--format", choices=FORMATS, default="txt")
    export.add_argument("--output", type=Path, help="file to write (default: standard output)")
    export.set_defaults(run=_export)

    import_ = commands.add_parser("import", help="transcribe an audio or video file")
    import_.add_argument("file", type=Path)
    import_.add_argument("--title", default="Imported recording")
    import_.add_argument("--model", required=True, help="catalog model name, e.g. small")
    import_.add_argument("--device", choices=DEVICES, default="auto")
    import_.add_argument("--language", default="auto", help='language code, or "auto"')
    import_.set_defaults(run=_import)

    record = commands.add_parser("record", help="record from the microphone and transcribe")
    record.add_argument("--title", default="Recording")
    record.add_argument("--model", required=True, help="catalog model name, e.g. small")
    record.add_argument("--device", choices=DEVICES, default="auto")
    record.add_argument("--language", default="auto", help='language code, or "auto"')
    record.add_argument("--microphone", help="input device name (default: the system default)")
    record.add_argument("--seconds", type=float, help="stop after this long (default: Ctrl+C)")
    record.add_argument("--input", type=Path, help="play this WAV instead of using a microphone")
    record.add_argument("--speed", type=float, default=1.0, help="playback speed of --input")
    record.set_defaults(run=_record)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return its exit code."""
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except USER_ERRORS as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
