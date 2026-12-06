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

Requires [uv](https://docs.astral.sh/uv/). uv downloads its own Python 3.13 and ignores any Python
already installed: with the Microsoft Store Python, the QML plugins fail to load ("Cannot load
library ...plugin.dll: The specified module could not be found"). If an old `.venv` was made with
another Python, delete it and run `uv sync` again.

```bash
uv sync
uv run ruff check && uv run ruff format --check
uv run basedpyright
uv run lint-imports
uv run pytest
```

Try it from the command line. The engine and the models are downloaded the first time they are
needed (or set `LECTURE_TRANSCRIBER_WHISPER_SERVER` to use your own `whisper-server`;
`python tools/build_engine.py <cpu|vulkan|openvino> <whisper.cpp dir> <out dir>` builds one).

```bash
uv run lecture-transcriber-core import lecture.mp3 --model small --language en
uv run lecture-transcriber-core record --model small --seconds 60
uv run lecture-transcriber-core export <id> --format srt
```

Set `LECTURE_TRANSCRIBER_DEBUG_WHEEL=1` to print the phase and the distances of every wheel and
touchpad event the window receives, to tune the touchpad scroll (Settings > Appearance > Touchpad
scroll speed).

### Windows builds

Windows Smart App Control blocks the unsigned engine, so the app cannot transcribe on Windows
with it on ([#6](https://github.com/KoyFC/lecture-transcriber/issues/6)). Until the builds are
signed, the Package and Engine Binaries workflows skip Windows. To build it again, set the
repository variable `WINDOWS_BUILDS` to `true` (Settings > Secrets and variables > Actions >
Variables); any other value skips Windows. The CI checks still run on Windows.

## License

[MIT](LICENSE)
