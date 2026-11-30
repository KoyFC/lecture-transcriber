# Phase 0 measurements

Linux only (CachyOS, Wayland, 16 cores, RTX 3060 Laptop plus Intel UHD), 2026-11-29.
Python 3.13.18, PySide6 6.12.0, Nuitka 4.4, whisper.cpp v1.9.6. Windows is not measured yet.

## Packaged window (Nuitka standalone, QtQuick and Layouts only)

| | `pyside6-deploy` defaults | Unused Qt libraries and QML plugins excluded |
|---|---|---|
| Installed size | 228.8 MB, 1875 files | 155.6 MB, 197 files |
| Zip | 79.1 MB | 55.3 MB |
| RAM, idle window (GPU renderer) | USS 168 MB, PSS 177 MB | USS 169 MB, PSS 178 MB |
| RAM, idle window (`QT_QUICK_BACKEND=software`) | not measured | USS 82 MB, PSS 86 MB |

- Excluding what the prototype never loads cuts the install by a third and changes nothing in RAM.
- The GPU renderer costs about 88 MB of RAM for a window that only shows text. The software
  renderer is worth considering for the final UI.
- What is left is `libicudata` (32 MB), `libpython` (31 MB) and the Qt core libraries.

## whisper-server with `tiny.en` loaded, idle

| Variant | Package (Linux) | RAM (USS) | GPU memory |
|---|---|---|---|
| cpu | 22 MB | 111 MB | none |
| vulkan, device 0 | 63 MB | 116 MB | none: device 0 is the Intel iGPU |
| vulkan, `-dev 1` | 63 MB | not measured | +226 MiB on the RTX 3060 |
| cuda | 842 MB | 357 MB | +327 MiB on the RTX 3060 |

- Vulkan picks device 0 by default, which here is the integrated GPU. The app must pass `-dev`.
- The CUDA package is large because of the cuBLAS libraries it redistributes.
- After the server stops, no process is left and the GPU memory returns to its idle value.

## Phase 1 spike: how `whisper-server` behaves on lecture-like audio

Same machine, whisper.cpp v1.9.6, 2026-11-29. Test audio: 7 minutes made from a public-domain
LibriVox reading (*Alice's Adventures in Wonderland*, chapter 1): 2 min of speech, 1 min of digital
silence, 1 min of room noise, 1 min of speech at -30 dB, 2 min of speech. Sent as 14 fixed 30 s
chunks, language `en`, temperature 0, model `small` unless noted.

### The engine's own signals do not detect hallucinations
- `no_speech_prob` is `0.0` for almost every segment, including silence. The only non-zero
  values appeared with `tiny.en` (0.57 on real speech, 0.95 on `[BLANK_AUDIO]`).
- `avg_logprob` of hallucinated segments is as high as that of real speech (-0.06 to -0.44).
- Silence and noise come out as bracketed tags (`[BLANK_AUDIO]`, `[BREAKING]`, `[END]`,
  `[no audio]`) or as phrases such as "Thank you for watching."
- A rule like `no_speech_prob > 0.6 and avg_logprob < -1.0` would have caught none of them.

### VAD removes the problem at its source
With `--vad-model ggml-silero-v5.1.2.bin` and `vad=true` on each request:
- Silence and noise produce no segments at all, and the -30 dB speech is kept in full.
- Segment times stay on the original timeline (mean difference 0.08 s, at most 0.84 s, against
  the run without VAD) and the last segment ends at 419.95 s of a 420 s file.
- It is also faster (RTF 0.017 against 0.024), because silence is not decoded.

### The `prompt` can lock the model into a loop
Feeding the previous text back as `prompt`, with the tags and phrases above counted as text
(without VAD), the model got stuck on `[END]` for four chunks and lost 2.5 minutes of real speech
(2999 characters in the speech part against 4003 without a prompt). With VAD on, or with junk
removed from the prompt, nothing is lost (4181 against 4158 characters). The prompt must only
carry text that passed the filters.

### Segments are cut in mid-word unless token timestamps are off
Recording a Spanish news broadcast from the microphone showed segments such as `cre` / `emos`
and `17 mes` / `as electorales`: with `verbose_json` the server turns on per-token timestamps, and
those make it wrap every segment at about 60 characters. Sending `token_timestamps=false` removes
the cuts and gives whole sentences (12 segments became 5 for the first 28 s).

### Speed (real-time factor = seconds of inference per second of audio; lower is faster)

| Model | Device | RTF (VAD on) |
|---|---|---|
| tiny.en | CPU (16 cores) | 0.025 |
| tiny.en | RTX 3060, Vulkan | 0.011 (VAD off) |
| small | RTX 3060, Vulkan | 0.017 |
| small | Intel UHD, Vulkan | 0.124 |
| small | CPU (16 cores) | 0.134 |

- The integrated GPU is no faster than the CPU: `auto` should only use a discrete GPU.
- Loading a model already in the page cache takes 0.3 to 0.5 s.
- Larger models (`medium`, `large-v3-turbo`) are measured with the two-hour test.

### Device list in the Vulkan server log
```
ggml_vulkan: Found 2 Vulkan devices:
ggml_vulkan: 0 = Intel(R) UHD Graphics (TGL GT1) (Intel open-source Mesa driver) | uma: 1 | ...
ggml_vulkan: 1 = NVIDIA GeForce RTX 3060 Laptop GPU (NVIDIA) | uma: 0 | ...
```
`uma: 1` marks the integrated GPU, and the number before `=` is what `-dev` takes.

### Packaged window with Controls, Dialogs and the core (Phase 1)
Same build as above (Linux, Nuitka standalone), now with Qt Quick Controls (Basic style only),
Templates, Dialogs, and the core with PyAV and NumPy, which the window starts as a daemon.

| | Phase 0 prototype | Phase 1 window |
|---|---|---|
| Installed size | 155.6 MB, 197 files | 373.2 MB, 610 files |
| Zip | 55.3 MB | 116.9 MB |
| RAM, window plus idle daemon (USS) | not measured | 153.7 MB |

- The growth is mostly the core: FFmpeg's libraries bundled with PyAV (`libavcodec`, `libx265`,
  and others, about 100 MB) and NumPy with its OpenBLAS (about 40 MB). Qt Controls and Dialogs
  add about 10 MB.
- The compiled program starts the daemon with `--core-daemon` and it answers `setup.status`.
  Nuitka needed `--include-package=av` (it missed `av._cyutil`) and
  `--include-package-data=lecture_transcriber_core` for the model and engine catalogs.
- The RAM was measured with `QT_QPA_PLATFORM=offscreen`, which uses the software renderer
  (Phase 0 measured 82 MB for the idle window that way), so it is not comparable to the 169 MB of
  the GPU renderer. It does not include the engine, which is loaded on demand.

## Phase 2: recordings index
Same machine, 2026-12-01. SQLite 3.54.1 with FTS5 (`unicode61 remove_diacritics 2`). 50 synthetic
two-hour lectures of 1400 segments each (70,000 segments, 12 words each, from a vocabulary of 200),
one of them with a rare word.

| | |
|---|---|
| First sync (index created from the folders) | 0.52 s |
| Sync with nothing changed | under 0.01 s |
| Search for the rare word | 0.2 ms |
| Search for two common words (100 results) | 32 ms |
| Search for a prefix that matches nearly every segment | 220 ms |
| List of the 50 recordings | 0.2 ms |
| Index size | 16.3 MB |

The index is not measured with real transcripts, only with generated text.

## Not measured yet
Windows; larger models; the peak during a long transcription; the window and the engine together; the window with the GPU renderer and Controls.

## Reproduce
```bash
cd packages/app/src/lecture_transcriber_app
uv run pyside6-deploy -c ../../pysidedeploy.spec --no-install --no-warn -f
cd ../../../..
uv run python tools/measure_footprint.py size "packages/app/dist/Lecture Transcriber.dist"
uv run python tools/measure_footprint.py ram 8 "packages/app/dist/Lecture Transcriber.dist/main.bin"
```
