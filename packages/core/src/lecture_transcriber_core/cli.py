"""Command line entry point of the core package."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from lecture_transcriber_core import __version__
from lecture_transcriber_core.download import DownloadError
from lecture_transcriber_core.engine.client import InferenceOptions
from lecture_transcriber_core.engine.errors import EngineError
from lecture_transcriber_core.engine.locate import find_whisper_server
from lecture_transcriber_core.engine.process import EngineProcess
from lecture_transcriber_core.models import ModelStore, UnknownModelError
from lecture_transcriber_core.remote_file import VerificationError

USER_ERRORS = (UnknownModelError, DownloadError, VerificationError, EngineError, OSError)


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


def _transcribe(args: argparse.Namespace) -> None:
    model = ModelStore.default().ensure_installed(args.model, _progress)
    binary = find_whisper_server(args.variant)
    with EngineProcess([str(binary)], model) as engine:
        print(engine.transcribe(args.audio, InferenceOptions(args.language)).text)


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

    transcribe = commands.add_parser("transcribe", help="transcribe an audio file")
    transcribe.add_argument("audio", type=Path)
    transcribe.add_argument("--model", required=True, help="catalog model name, e.g. tiny.en")
    transcribe.add_argument("--variant", choices=["cpu", "vulkan", "cuda"], default="cpu")
    transcribe.add_argument("--language", default="auto", help='language code, or "auto"')
    transcribe.set_defaults(run=_transcribe)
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
