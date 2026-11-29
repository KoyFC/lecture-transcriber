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
