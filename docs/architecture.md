# Architecture

## Packages
- `packages/core` (`lecture_transcriber_core`): engine management, model downloads,
  transcription client and CLI. No UI dependencies.
- `packages/app` (`lecture_transcriber_app`): QML interface (PySide6-Essentials). Depends on `core`.

## Boundary rule
`core` must never import `app`, `PySide6` or `shiboken6`. It is enforced three ways:
an import-linter contract (`uv run lint-imports`), a test that imports `core` in a clean
interpreter and checks `sys.modules`, and a test that scans `core`'s declared dependencies.

## Processes
The UI window, the core daemon (phase 1) and `whisper-server` are separate processes.
The model is loaded only while transcribing. In phase 0 the app launches the core CLI
as a child process.

## Engines
`whisper-server` comes in four builds: `cpu` and `vulkan`, downloaded on the first run, and the
optional `cuda` and `openvino`, which the user downloads from Settings (they are large: the CUDA
libraries and the OpenVINO runtime). `prepare_engine` picks one for the `auto` and `gpu` devices, in
this order: CUDA, a discrete Vulkan GPU, OpenVINO on an Intel GPU or CPU, and the CPU. It skips a
build that is not installed, and probes the others by starting them and reading the device list they
print. OpenVINO only runs the encoder, so it also needs the model's encoder files next to the model
(`ggml-<model>-encoder-openvino.xml` and `.bin`); the model catalog lists them and the store
downloads them.

## Storage
The source of truth is on disk, in the user data folder:
- `recordings/<id>/` holds one recording: `recording.json` (title, date, status, subject...), the
  audio, `live.jsonl` and `transcript.json`.
- `subjects.json` holds the subjects (id, name, color) and `settings.json` the settings.
- `index.sqlite3` is a cache of the recordings and their transcripts (an FTS5 table, one row per
  segment). The daemon brings it up to date when it starts, reading only the recordings whose files
  changed, and updates a recording whenever its status or subject changes. If the file is deleted,
  damaged or from another version it is made again from the folders, so it is always safe to delete.
