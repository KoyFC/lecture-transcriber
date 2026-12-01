# Changelog

All notable changes to Lecture Transcriber are written here, newest version first.

- Changes go under the topmost `## vX.Y.Z` heading while they are in development. That heading is the version in progress and has no date.
- When a version is published, replace `vX.Y.Z` with its number and add the date (`## v0.3.0 - 2026-12-01`), and start a new `## vX.Y.Z` section above it.
- Each section uses `Added`, `Changed`, `Fixed` and `Removed`, and leaves out the ones it has no entries for.
- The Release workflow copies a version's section into its GitHub release.

## vX.Y.Z

### Added
- Right-clicking a recording opens a menu to rename it, change its subject, transcribe it (if it was left out of the queue or failed) or delete it (marked with a trash icon), with a confirmation, for good. Clicking a recording that is not transcribed yet asks to add it to the queue instead of opening its empty transcript. The daemon answers `recording.rename` and `recording.delete`.
- Settings > Appearance: the window follows the system light or dark mode, or is set to Light or Dark. It is saved as `appearance` in `settings.json` and the daemon's `settings.set` accepts it.
- Settings > Device has a new `igpu` option for the integrated GPU: OpenVINO on it if it is an Intel one and OpenVINO is installed, else Vulkan. It is also accepted by `settings.set` and `--device`. The daemon's `devices.gpus` tells which GPUs are `integrated`, and Settings only offers `gpu` and `igpu` when the computer has such a GPU (a saved one is always shown).
- Settings > Transcription > Live model: a smaller model for the text shown while recording, so it appears sooner on slow computers. It is downloaded when chosen, and "Same as model" (the default) keeps using the model for both. The final transcript always uses the model. It is saved as `live_model` in `settings.json` and the daemon's `settings.set` accepts it.
- A transcription queue: recordings wait for their final pass one at a time, and the one that joined first goes first by default (the one already running is never interrupted). Settings > Transcription > Transcription order switches to the newest one first; it is saved as `queue_order` in `settings.json`, and the daemon's `settings.set` accepts it and applies it at once to the recordings queued afterwards. A block at the bottom of the sidebar, always shown ("Queue empty" when there is nothing to transcribe), shows "Transcribing 1 / 3" with a progress bar while something is transcribing and opens the new Queue page, which lists the running recording with its progress and the waiting ones in the order they will run, each with its subject, date and length so that recordings with the same title can be told apart. The waiting ones are dragged (from anywhere but their buttons) or moved with arrows to change their order: while one is dragged a copy follows the pointer and a gap shows where it would land, and no transcription starts during the drag nor for two seconds after any move, and a Remove button leaves one out of the queue, in a "To transcribe" section (status `pending`) where it stays, also after a restart, until "Add to queue" queues it again. The running one cannot be moved or removed. The daemon sends `queue` events (with the `pending` recordings; every recording in them carries `created`, `duration_s`, `subject_name` and `subject_color`) and answers `queue.list`, `queue.move`, `queue.remove`, `queue.hold` and `queue.release` (the last two pause and resume the start of waiting transcriptions); `recording.retry` also queues a `pending` recording.
- The Recordings page shows the recordings as a list or as a grid of cards, switched with the buttons at its top right.
- A Home page, the first one the window shows. It greets by the time of day and shows the latest recording, which opens on a click and shows "Transcribing now" while it is being transcribed, and a summary of the queue that opens the Queue page.
- A recorder bar, always at the bottom of the window, on every page: the microphone (which can also be changed while recording, without a gap in the recording), the subject and a Record button; while recording, the time, the input level, the last words heard (a click opens the whole live text above the bar) and a Stop button. Recording moved here from the Recordings page, which keeps Import: what is imported goes to the subject being filtered on. The daemon switches the microphone in use when `settings.set` changes `microphone` during a recording.
- A recording that is not transcribed yet (still waiting, being transcribed, left out of the queue or failed) opens with a banner saying its text is provisional: it is only what the live transcript showed while recording. The text is replaced by the final transcript, without reopening, when it is done.
- Settings > Transcription > Detected devices lists the GPUs found, at the right, by name and kind (integrated or dedicated), says "Searching…" until the daemon has answered, or says why there are none: they are only detected once a model is installed.
- While recording, a red border around the window, a "REC" indicator with the elapsed time in the status bar show on every page.
- An "Open folder" button on the Recordings page, which shows the folder with all the recordings in the file manager, and a "Show in folder" entry in the menu of a recording, which shows the folder of that recording (its audio and transcript).
- The right-click menu of a recording also works on the latest recording of Home.
- A history under the queue on the Queue page: the latest 20 transcriptions that finished, which open on a click, have the same right-click menu as in Recordings and lead to the Recordings page with "All recordings". An empty queue no longer hides it: it says "Nothing to transcribe" above it.
- The Queue block of the sidebar has an icon, and each drop-down of the settings is as wide as the option chosen, with its text at the right. A drop-down's list is as wide as its longest option, such as a microphone's full name.

### Changed
- Stopping a recording asks for its name and whether to transcribe it now. "Add to queue" queues it; "Keep for later" (or Esc) leaves it in "To transcribe" until it is added from the Queue page, from the context menu or by clicking it. The daemon's `record.stop` replies with the `id` and `title` and leaves the recording `pending`; a recording cut short by closing the app is still transcribed on the next start.
- The Recordings page limits the list to a subject with folders, like a file browser, instead of a drop-down: with no folder open, each subject and "No subject" (the recordings without a subject) are folders above all the recordings, and opening one shows only its recordings, under a "Recordings › Subject" title that leads back; the search stays within the folder open. The daemon's `recordings.list` and `search` accept `unassigned`.
- `auto` and `gpu` no longer use an integrated GPU: `auto` uses a discrete GPU, else the CPU (with OpenVINO if that is an Intel one), and `gpu` fails if there is no discrete GPU. Settings > Extra engines says OpenVINO uses the GPU only with `igpu`.
- The window follows the new design: a sidebar with Home, Recordings, Subjects and Settings, a status bar, restyled pages, a recording card with a moving level meter and the live transcript, an Export menu for the transcript and a restyled setup wizard.
- Subject colors are the eight of the design. Subjects that already exist keep their color, and new ones are blue instead of black.
- The live transcript starts within seconds instead of after 20 to 30 s: it transcribes chunks of 4 to 8 s, and joins the ones that pile up (up to 30 s) when the engine is slower than the speech. The final transcript is unchanged.
- The Package and Engine Binaries workflows skip Windows unless the repository variable `WINDOWS_BUILDS` is `true`, while Smart App Control blocks the unsigned engine (#6). Releases have no Windows installer or engines meanwhile.

### Fixed
- Scrolling with the mouse wheel or the touchpad works like in a web browser in every list, the transcript, the settings and the drop-downs: a notch of the wheel glides 132 pixels instead of a few, a high-resolution wheel in proportion, and a touchpad follows the fingers and coasts on when they lift. Qt on Wayland reports every wheel as a touchpad, which made the app fall back to Qt's slow default scrolling.
- The list of recordings jumped back to the top when a recording was opened and closed, or when any recording changed. It is now updated in place and keeps where it was scrolled to.
- The Record button says "Starting…" and is disabled until the recording has started, instead of giving no feedback.
- Recordings left as "Recording" or "Transcribing" after the app was killed or crashed stay that way forever: the daemon now repairs them when it starts and runs their transcription (or marks them "Failed" if there is no model to do it).
- Retrying a recording that is already waiting to be transcribed is refused instead of running it twice.
- Pressing Stop no longer leaves the window looking frozen: the button says "Stopping…" and the recording card "Saving the recording…" while the chunk being transcribed finishes, then a bar says "Starting the transcription…" and "Transcribing…" until the transcript is done. The daemon also answers other requests meanwhile.
- The whole computer no longer freezes (black screen, forced power-off) when transcribing on an Intel integrated GPU: `auto` and `gpu` ran OpenVINO on it, and its driver (Xe with `intel-compute-runtime`) got stuck on a Core Ultra 7 258V under Fedora. Only the new `igpu` device does that now.
- Downloading a model or an engine from the settings gave no feedback: the progress showed at the bottom of the page, out of sight. It now replaces the drop-down or button of its row and also shows in the status bar on every page, with the percentage.

## v0.3.1 - 2026-11-30

### Changed
- The Package workflow also opens the compiled window for 20 seconds and fails if it closes earlier, and it keeps the C compiler cache of Nuitka between runs.
- uv always uses a Python it installed itself, never the one already on the computer: with the Microsoft Store Python the QML plugins could not load their Qt libraries, so the window and its tests failed when run from the source.

### Fixed
- The Windows program no longer crashes when it opens ("Nuitka: A segmentation fault has occurred"). On Windows Nuitka sets the window icon through Qt Widgets, which the build left out; it is now included, which makes the installation about 10 MB larger.

## v0.3.0 - 2026-11-30

### Added
- Subjects: named groups with a color (black when created, or none) that recordings are assigned to, by hand, when they start or are imported or later, even while they are still being transcribed. They are kept in `subjects.json` in the user data folder and in a `subject` field of each recording's `recording.json`. The daemon has `subjects.list`, `subjects.create`, `subjects.update` and `subjects.delete`, `recording.set_subject`, a `subject` argument for `record.start`, `import` and `recordings.list`, and a `subject_colors` setting that turns every color off. Deleting a subject leaves its recordings without one. The window has a Subjects page (add, rename, pick one of eight provisional colors or none, delete), a subject picker next to Record and Import and another on each recording, and a "Show subject colors" setting. The list of recordings shows each one's subject and color and can be limited to one subject.
- Search across all transcripts: the daemon's `search` command finds the segments that contain every word typed (the last one may be unfinished), ignoring case and accents, best matches first, at most 100, with the matched words marked, optionally within one subject. The text of a recording is searchable once it has stopped recording. The window has a search box above the list of recordings (limited to the chosen subject) that shows the matching passages, and opening one scrolls the transcript to it.
- The Engine Binaries workflow also builds `whisper-server` with OpenVINO 2026.4.1 for Linux and Windows. The Windows build is untested on real hardware.
- An optional OpenVINO engine. `auto` and `gpu` now try a discrete Vulkan GPU first, then OpenVINO on an Intel GPU or CPU, and the CPU last; the engine is skipped if it is not installed. OpenVINO speeds up the encoder only (about 1.5 times with `small` and 3.6 times with `large-v3-turbo` on an Intel Arc 140V GPU) and needs the model's OpenVINO encoder, which the catalog now lists and the app downloads next to the model. The daemon has `engines.list`, `engines.install`, `engines.remove` and `devices.gpus`, and Settings has an "Extra engines" section that offers each published engine and suggests it when there is an Intel GPU.

### Changed
- The list of recordings comes from a SQLite index (`index.sqlite3` in the user data folder) instead of reading every recording folder. The folders stay the source of truth: the index is brought up to date when the daemon starts and is made again by itself if it is deleted, damaged or from another version, so deleting it is always safe.

### Fixed
- Downloading the engine or a model no longer prints a `KeyError: 'id'` traceback on every progress event: the recording controller now ignores download progress.

## v0.2.0 - 2026-11-29

> **Windows does not work yet.** Windows Smart App Control blocks the installer, the program and the engine because they are not signed (#6). This version is for Linux; on Windows it only runs with Smart App Control off, which is not recommended.

### Added
- `lecture-transcriber-core record` records from the microphone (or plays a WAV as one with `--input`) and transcribes live in chunks cut at pauses, each one continuing from the text before it. When the recording ends a second, more careful pass transcribes all of it. Recordings are saved in one folder each in the user data folder; the audio is written to disk as it arrives, so a slow or crashed engine never loses audio, and the engine is restarted if it dies or hangs.
- `lecture-transcriber-core import <file>` transcribes any audio or video file (decoded with PyAV, which bundles ffmpeg) with the same final pass. When a recording is done its audio is compressed to Opus at 32 kbps (about 28 MB for two hours) and the WAV is deleted only after the Opus file has been decoded and has the right length.
- `lecture-transcriber-core engines install [--variant cpu|vulkan]` downloads the `whisper-server` build published in this repository's release (verified by size and SHA-256), and `record` and `import` do it by themselves when it is missing. Both take `--device auto|gpu|cpu`: `auto` uses a discrete GPU through Vulkan if there is one and the CPU otherwise (an integrated GPU measured no faster than the CPU), `gpu` insists on a GPU and fails if there is none.
- On Windows the engine is put in a job object, so it dies with the program even if the program is killed.
- `lecture-transcriber-core export <id> --format txt|md|srt` writes a recording's transcript as plain text, Markdown (title, date and a timestamp every five minutes) or SRT subtitles of at most two lines and seven seconds. Paragraphs break at pauses and, in long stretches of speech, at the end of a sentence.
- Silences are skipped with the Silero voice activity detector (a small model in the catalog), and the tags and stock phrases Whisper writes for silence (`[BLANK_AUDIO]`, "Thank you for watching") are dropped. A measurement on lecture-like audio showed that the engine's own confidence values do not tell these apart from speech; see `docs/measurements.md`.
- `python -m lecture_transcriber_core.daemon` serves the window: it reads one JSON request per line on standard input, answers on standard output and sends events (levels, segments, progress, status) as they happen. It records, imports, exports, installs the engine and models, and keeps the few settings (microphone, language, model, device). When its input closes it stops and saves the recording in progress.
- The window lists the recordings (title, date, length, status) and opens one to read its transcript with a timestamp per segment and selectable text. It uses the Qt Quick Controls Basic style.
- The window records: a Record/Stop button, a level meter, the live text as it is transcribed, the engine state, and the progress of the final pass.
- The window imports an audio or video file with an Import button and exports the open transcript as txt, md or srt with an Export button (the file name's extension picks the format).
- A settings page chooses the microphone, the language, the model (a model that is not installed is downloaded first, with progress) and the device (auto, GPU or CPU).
- On first run (or when the engine or the chosen model is missing) a wizard asks for the language and whether speed, balance or accuracy matters more, suggests a model (`tiny`, `small` or `large-v3-turbo`; `tiny.en` for English), and downloads the engine and the model with progress. Accuracy is meant for computers with a dedicated GPU: larger models have not been measured on the CPU, and `small` already needs about 0.13 times real time on a 16-core one.
- The Package workflow builds a Windows installer (Inno Setup, installs for the current user without administrator rights) and a Linux AppImage that carries PortAudio for the microphone. They do not include the engine or the models: the first-run wizard downloads them. It is run by hand from the Actions tab; with a version it attaches the installers to that release.

### Changed
- The window no longer runs the core command line: it starts the core daemon as a child process and talks to it, and closing the window makes the daemon save a recording in progress. The prototype's "Transcribe sample" button is gone; the window now only shows whether the core is ready.

## v0.1.0 - 2026-11-29

### Added
- A uv workspace on Python 3.13 with two packages: `core`, which has no UI dependencies, and `app`, the QML interface. An import-linter contract and a test keep `core` from importing `app` or Qt.
- Whisper models are downloaded to the user data folder and verified by size and SHA-256, resuming interrupted downloads. `lecture-transcriber-core models list` and `models download` use a catalog of seven GGML models pinned to a Hugging Face revision.
- `whisper-server` runs as a child process of `core`: it is started on a free localhost port, waited for until the model is loaded, asked to transcribe over HTTP and stopped afterwards, and it is killed with its parent on Linux.
- `lecture-transcriber-core transcribe <audio> --model <name> --variant cpu|vulkan|cuda` downloads the model if needed, starts the engine, prints the text and stops the engine. An end-to-end test (`pytest -m e2e`) runs it against the real `whisper-server` on a sample of public-domain speech.
- A prototype QML window (QtQuick and Layouts only, no Controls style) whose button runs the core CLI in a separate process and shows the transcript, used to measure the installed size and the RAM of the interface.
- The prototype is packaged with `pyside6-deploy` (Nuitka, standalone), leaving out the Qt libraries and QML plugins it does not use: 155.6 MB installed on Linux instead of 228.8 MB. `tools/measure_footprint.py` measures the installed size and the RAM of any command, and the results are in `docs/measurements.md`.
- The Engine Binaries workflow builds `whisper-server` v1.9.6 for Windows and Linux with CPU and Vulkan, which upstream does not publish. It is run by hand from the Actions tab; with a version it also drafts the release, and without one it only builds.
