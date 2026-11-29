# lecture-transcriber

Local lecture transcription on any GPU, built on [whisper.cpp](https://github.com/ggml-org/whisper.cpp).
Everything runs on your machine.

> **Status:** early development (phase 0). There is no installable app yet.
> See the [roadmap](docs/ROADMAP.md) and the [changelog](CHANGELOG.md).

## How it works

- `packages/core`: no UI dependencies. Downloads and verifies models, runs `whisper-server` as a
  helper process and talks to it over HTTP. It has a command line interface.
- `packages/app`: the QML interface (PySide6). It runs `core` as a separate process.

More in [docs/architecture.md](docs/architecture.md).

## Development

Requires [uv](https://docs.astral.sh/uv/) and Python 3.13.

```bash
uv sync
uv run ruff check && uv run ruff format --check
uv run basedpyright
uv run lint-imports
uv run pytest
```

Try the engine from the command line. Until engine releases are published, build or download a
`whisper-server` yourself and point `LECTURE_TRANSCRIBER_WHISPER_SERVER` at it
(`python tools/build_engine.py <cpu|vulkan> <whisper.cpp dir> <out dir>` builds one).

```bash
uv run lecture-transcriber-core models download tiny.en
LECTURE_TRANSCRIBER_WHISPER_SERVER=/path/to/whisper-server \
  uv run lecture-transcriber-core transcribe packages/core/tests/data/jfk.wav --model tiny.en
```

## License

[MIT](LICENSE)
