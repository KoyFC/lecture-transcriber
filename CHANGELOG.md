# Changelog

All notable changes to Lecture Transcriber are written here, newest version first.

- Changes go under the topmost `## vX.Y.Z` heading while they are in development. That heading is the version in progress and has no date.
- When a version is published, replace `vX.Y.Z` with its number and add the date (`## v0.3.0 - 2026-12-01`), and start a new `## vX.Y.Z` section above it.
- Each section uses `Added`, `Changed`, `Fixed` and `Removed`, and leaves out the ones it has no entries for.
- The Release workflow copies a version's section into its GitHub release.

## vX.Y.Z

## v0.1.0 - 2026-11-29

### Added
- A uv workspace on Python 3.13 with two packages: `core`, which has no UI dependencies, and `app`, the QML interface. An import-linter contract and a test keep `core` from importing `app` or Qt.
- Whisper models are downloaded to the user data folder and verified by size and SHA-256, resuming interrupted downloads. `lecture-transcriber-core models list` and `models download` use a catalog of seven GGML models pinned to a Hugging Face revision.
- `whisper-server` runs as a child process of `core`: it is started on a free localhost port, waited for until the model is loaded, asked to transcribe over HTTP and stopped afterwards, and it is killed with its parent on Linux.
- `lecture-transcriber-core transcribe <audio> --model <name> --variant cpu|vulkan|cuda` downloads the model if needed, starts the engine, prints the text and stops the engine. An end-to-end test (`pytest -m e2e`) runs it against the real `whisper-server` on a sample of public-domain speech.
- A prototype QML window (QtQuick and Layouts only, no Controls style) whose button runs the core CLI in a separate process and shows the transcript, used to measure the installed size and the RAM of the interface.
- The prototype is packaged with `pyside6-deploy` (Nuitka, standalone), leaving out the Qt libraries and QML plugins it does not use: 155.6 MB installed on Linux instead of 228.8 MB. `tools/measure_footprint.py` measures the installed size and the RAM of any command, and the results are in `docs/measurements.md`.
- The Engine Binaries workflow builds `whisper-server` v1.9.6 for Windows and Linux with CPU and Vulkan, which upstream does not publish. It is run by hand from the Actions tab; with a version it also drafts the release, and without one it only builds.
