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
`whisper-server` comes in three builds: `cpu` and `vulkan`, downloaded on the first run, and the
optional `openvino`, which the user downloads from Settings (it carries the OpenVINO runtime).
`prepare_engine` picks one by device: `auto` uses a discrete Vulkan GPU, else OpenVINO on an Intel
CPU, else the CPU; `gpu` needs a discrete one; `igpu` needs an integrated one and runs OpenVINO on it
if it is Intel (else Vulkan); `cpu` is the CPU. The integrated GPU is never chosen by itself: an Intel
one hung the whole desktop under OpenVINO. It finds the Vulkan GPUs by starting that build and
reading the device list it prints, and skips OpenVINO if it is not installed. OpenVINO only runs the
encoder, so it also needs the model's encoder files next to the model
(`ggml-<model>-encoder-openvino.xml` and `.bin`); the model catalog lists them and the store
downloads them.

## Interface
The QML window follows the Figma file "Lecture Transcriber UI". `qml/theme/Theme.qml` holds every
color, spacing and font size, with one palette per theme and mode (a new theme is one more entry).
Controls in `qml/controls/` read only `Theme`; pages in `qml/pages/` assemble them. What is shown
while recording (level meter, live transcript) lives in `qml/recording/`, and only
`RecordingPanel.qml` reads the recorder for it.

## AI summaries
`summary/` in `core` turns a transcript into Markdown: `prompt.py` holds the instructions and
formats the transcript, `providers.py` has one function per provider (Claude through the Anthropic
SDK, Gemini and OpenAI-compatible servers through `httpx`) and `chatgpt.py` signs in with the
user's ChatGPT account (OpenAI's "Sign in with ChatGPT" for open-source apps) and keeps the refresh
token in the keyring. The daemon runs it from
`summary.generate` after checking that the user accepted that provider, and writes the result next to
the transcript as `summary.md`. API keys live in the system keyring (`secrets_store.py`), never in
`settings.json`, and never reach the window: the daemon only says whether a key exists. Nothing is
sent anywhere unless the user asks for a summary.

## Storage
The source of truth is on disk, in the user data folder:
- `recordings/<id>/` holds one recording: `recording.json` (title, date, status, subject...), the
  audio, `live.jsonl`, `transcript.json` and, if one was asked for, `summary.md`.
- `subjects.json` holds the subjects (id, name, color) and `settings.json` the settings.
- `index.sqlite3` is a cache of the recordings and their transcripts (an FTS5 table, one row per
  segment). The daemon brings it up to date when it starts, reading only the recordings whose files
  changed, and updates a recording whenever its status or subject changes. If the file is deleted,
  damaged or from another version it is made again from the folders, so it is always safe to delete.
