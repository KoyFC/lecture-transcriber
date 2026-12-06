# Roadmap

The first goal is a single one: transcribe lectures well, locally, on any vendor's GPU.
Everything else (subjects, speakers, AI) comes later, once that base is solid. Phases go in
order, but one can start while the previous one still has work left that it does not depend on
(phase 2 started with #4 and #6 open).

## Principles
- **Don't reinvent transcription.** whisper.cpp's `whisper-server` runs as a helper process
  (Vulkan and CPU for now) and the app talks to it over HTTP.
- **One repo, two packages.** `core` has no UI dependencies; `app` is the QML interface (PySide6, no webview).
- **Lightweight.** The model is loaded only while transcribing, and the window is a separate process.
- **No default model.** A first-run wizard picks quality, speed and language.
- Windows and Linux first; macOS later.

## Phase 0 · Foundations
Done when the app starts the engine, sends it a test clip and gets text back.
- [x] uv workspace with `core` and `app`, Python 3.13
- [x] `whisper-server` as a helper process: start, stop, health check
- [x] Download and verify models (size and SHA-256)
- [x] Build `whisper-server` with Vulkan and CPU for Windows and Linux in CI (CUDA and others later)
- [x] Minimal QML prototype to measure real install size and RAM

## Design
Not tied to a phase.
- [x] Design the main screen and the color system in Figma

## Phase 1 · Transcribe well
Done when a 2-hour lecture comes out as a reliable transcript, with no crashes and no lost audio. The two-hour synthetic run still fails three of its checks: #4.
- [x] Record from the microphone (system audio comes later)
- [x] Live transcription in chunks, passing context between them
- [x] A second, polishing pass over the whole recording when it ends
- [x] Import audio and video files (video via ffmpeg) and run the same final pass
- [x] Filter hallucinations and repetitions typical of silences
- [x] Storage: one folder per recording (the SQLite index moved to phase 2, where search needs it)
- [x] Recording list and transcript view
- [x] Export to plain text, Markdown and SRT
- [x] First-run wizard: quality versus speed and language, then download the matching model
- [x] Minimal settings: microphone, language, model and device (auto, GPU or CPU)
- [ ] Windows and Linux builds (the Package workflow is written but has not run, and Windows Smart App Control blocks unsigned programs: #6)

## Phase 2 · Subjects
- [x] Create subjects and assign recordings by hand
- [x] A color per subject (blue by default, can be turned off)
- [x] A rebuildable SQLite index of the recordings
- [x] Full-text search across transcripts

## Phase 3 · Who is speaking
- [ ] Pick a diarization engine: sherpa-onnx (light, CPU) or pyannote (more accurate, needs PyTorch)
- [ ] Tag each segment with its speaker and let the user name speakers

## Phase 4 · Candidates
- [x] AI summaries: a Summarize button that sends the text of a transcript to Claude, Gemini or an
  OpenAI-compatible server
- [ ] Sign in with ChatGPT for the summaries

No order or commitment: asking your notes, exam and deadline dates detected in lectures, system
audio capture, macOS support.

## Extra · More engine backends
No specific order; any of these can be done at any time.
- [x] CUDA build of `whisper-server`: built and measured, then dropped. On an RTX 3060 it was 24% faster than Vulkan with `small` and the same with `large-v3-turbo`, for a 640 MB download and a long build in CI (see `docs/measurements.md`). Only worth bringing back if Vulkan turns out to be slow or broken on some NVIDIA cards
- [x] OpenVINO build of `whisper-server` (Intel CPUs, integrated GPUs and NPUs; it speeds up the encoder only)
- [x] Choose the engine in `auto` and `gpu` (Vulkan, OpenVINO, CPU), download the OpenVINO encoders with the models and offer OpenVINO in Settings
- [x] Publish the OpenVINO builds in a release and add them to `catalog/engines.json`

## Extra · Separate engine and app releases
No specific order; any of these can be done at any time.
- [ ] Release the engines apart from the app: the Engine Binaries workflow creates its own pre-release (a tag such as `engines-v1.9.6`) with only the eight builds and `SHA256SUMS`, and the Package workflow creates the app's draft release (`vX.Y.Z`) with only the installers, instead of attaching them to a release the engine workflow drafted
- [ ] `tools/update_engines_catalog.py <tag>`: rewrite `catalog/engines.json` from the `SHA256SUMS` of an engine release, so the commit after an engine release needs no hash copied by hand
- [ ] ccache of the engine builds: drop the whisper.cpp commit from the cache key (ccache already invalidates by content) and avoid the duplicate build a push to `main` starts next to a release run

## Extra · Updates
No specific order; any of these can be done at any time.
- [ ] Detect a new version: the app checks the latest GitHub release at most once a day (can be turned off in Settings) and tells the user when a newer one exists, with a link to download it
- [ ] Gear Lever updates on Linux: embed AppImage update information (GitHub Releases, `zsync`) when building the AppImage, and publish the `.zsync` file with each release, so Gear Lever can update it
- [ ] Automatic updates: download and install the new version from inside the app (Windows installer; the AppImage updates itself through Gear Lever or `appimageupdatetool`). Only if detection alone proves too little

## Undecided
Class schedules and automatic recording; syncing with a phone or across computers.
