"""Command line entry point of the core package."""

import argparse
import sys
from collections.abc import Sequence

from lecture_transcriber_core import __version__
from lecture_transcriber_core.download import DownloadError
from lecture_transcriber_core.models import ModelStore, UnknownModelError
from lecture_transcriber_core.remote_file import VerificationError


def _progress(done: int, total: int) -> None:
    print(f"\r{done / 1e6:8.1f} / {total / 1e6:.1f} MB", end="", file=sys.stderr, flush=True)


def _cmd_models_list(_: argparse.Namespace) -> int:
    store = ModelStore.default()
    for spec in store.specs():
        state = "installed" if store.is_installed(spec) else "not installed"
        print(f"{spec.name:16} {spec.remote.size / 1e6:9.1f} MB  {state}")
    return 0


def _cmd_models_download(args: argparse.Namespace) -> int:
    try:
        path = ModelStore.default().ensure_installed(args.name, _progress)
    except (UnknownModelError, DownloadError, VerificationError) as exc:
        print(f"\nerror: {exc}", file=sys.stderr)
        return 1
    print(f"\n{path}", file=sys.stderr)
    print(path)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(prog="lecture-transcriber-core")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    models = sub.add_parser("models", help="manage Whisper models").add_subparsers(
        dest="models_command", required=True
    )
    models.add_parser("list", help="list catalog models").set_defaults(func=_cmd_models_list)
    download = models.add_parser("download", help="download and verify a model")
    download.add_argument("name")
    download.set_defaults(func=_cmd_models_download)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI."""
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
