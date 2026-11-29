"""Command line entry point of the core package."""

import sys
from collections.abc import Sequence

from lecture_transcriber_core import __version__


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI. Sub-commands are added in later steps."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["--version"]:
        print(__version__)
        return 0
    print("usage: lecture-transcriber-core --version", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
