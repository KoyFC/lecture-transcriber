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

## CUDA engine
CUDA was measured and then not shipped: the gain over Vulkan was small for a 640 MB download and
a long CI build. The build code is in the history of `tools/build_engine.py` and `engine.yml`.

Same machine, 2026-11-30. whisper.cpp v1.9.6 built with CUDA 13.5 and GCC 16.2
(`tools/build_engine.py cuda`, architectures `75;80;86;89;120`). Audio: the first 7 minutes of
LibriVox's *Alice's Adventures in Wonderland*, chapter 1 (continuous speech, no silences), language
`en`, VAD on, beam size 5, `tools/measure_rtf.py`. These numbers use the options of the final
pass and a different audio, so they are not comparable with the RTF table of the phase 1 spike.

| Model | Device | RTF (warm) |
|---|---|---|
| small | CPU, 4 threads (the server default) | 0.23 |
| small | CPU, `-t 8` | 0.156 |
| small | CPU, `-t 16` | 0.16 to 0.18 |
| small | RTX 3060, Vulkan `-dev 1` | 0.033 |
| small | RTX 3060, CUDA | 0.025 |
| large-v3-turbo | RTX 3060, Vulkan `-dev 1` | 0.028 |
| large-v3-turbo | RTX 3060, CUDA | 0.029 |

- CUDA is 24% faster than Vulkan with `small` and the same with `large-v3-turbo`.
- With `tiny.en` loaded the CUDA server uses 340 MB of RAM (USS) and 328 MiB of GPU memory.
- `whisper-server` runs with `min(4, cores)` threads unless `-t` is given. The engine launch does
  not pass it, so the CPU runs use 4 of the 16 threads.
- FlashAttention matters: `-nfa` at runtime gives 0.032 (`small`) and 0.040 (`large-v3-turbo`), and
  building with `GGML_CUDA_FA=OFF` gives 0.14 to 0.16. Keep the default.

### Package size
| File | Size |
|---|---|
| `libcublasLt` | 527 MB |
| `libggml-cuda` (5 architectures) | 239 MB |
| `libcublas` | 55 MB |
| everything else | about 20 MB |
| Unpacked | 842 MB |
| `.tar.gz` | 640 MB |
| `.tar.xz` | 591 MB |

- `libggml-cuda` is 74 MB with only `86`, so each architecture adds about 40 MB. cuBLAS cannot be
  made smaller, and compression saves less than 10%.
- `GGML_CUDA_COMPRESSION_MODE` already defaults to `size`.

### Build time
| Build | Wall time (16 cores) |
|---|---|
| 5 architectures | 30 min 55 s (25,880 s of CPU, 7.2 hours) |
| `86` only | 7 min 11 s |
| `86`, only `f16-f16` FlashAttention kernels | 7 min 54 s, same RTF |

- The time grows with the number of architectures (about 86 CPU-minutes each). A GitHub runner has
  4 cores, so five architectures would take around 1.8 hours there if its cores were as fast as
  these (not measured).
- `ccache` was active on this machine; the figures above are from builds that did not hit it.

### The sibling project
`class-transcripter` runs faster-whisper 1.2.1 (CTranslate2 4.9.1) with its own `Transcriptor`,
beam size 5 and its VAD filter, on the same audio:

| Model | Device | RTF |
|---|---|---|
| small | RTX 3060, float16 | 0.019 |
| large-v3-turbo | RTX 3060, float16 | 0.025 to 0.027 |
| small | CPU (16 threads), int8 | 0.077 |

On the GPU `whisper-server` is a third slower with `small` and about the same with
`large-v3-turbo`. On the CPU it is two to three times slower (int8 against fp16 weights, and the
4 default threads).

## OpenVINO engine
Same machine, 2026-11-30 (Intel UHD Graphics of the i7-11800H, no NPU). whisper.cpp v1.9.6 built
with OpenVINO 2026.4.1 (`tools/build_engine.py openvino`, Ubuntu 22.04 archive, 1 min 50 s on 16
cores). Same options and audio as the CUDA section; `large-v3-turbo` uses only the first 2
minutes. OpenVINO only runs the encoder: the decoder stays on the CPU, which is why `-t` still
matters. The encoders are the `openvino_encoder_model.xml` and `.bin` of
`OpenVINO/whisper-<model>-fp16-ov` on Hugging Face, renamed to `ggml-<model>-encoder-openvino.*`
and put next to the ggml model. The Intel GPU needs the OpenCL driver (`intel-compute-runtime`
26.40, which was not installed here, so it was unpacked into a temporary folder).

| Model | Device | RTF (warm), 4 threads | RTF (warm), `-t 8` |
|---|---|---|---|
| tiny.en | CPU | | 0.036 |
| tiny.en | OpenVINO, CPU | | 0.032 |
| small | CPU | 0.224 | 0.156 |
| small | OpenVINO, CPU | 0.169 | 0.126 |
| small | OpenVINO, GPU (UHD) | 0.159 | 0.125 |
| small | Vulkan, GPU (UHD) | 0.216 | |
| large-v3-turbo | CPU | | 0.414 |
| large-v3-turbo | OpenVINO, CPU | | 0.231 |
| large-v3-turbo | OpenVINO, GPU (UHD) | | 0.188 |

- The speedup grows with the encoder: 1.1 times with `tiny.en`, 1.2 to 1.3 with `small`, 1.8 with
  `large-v3-turbo` on the CPU and 2.2 on the integrated GPU.
- The renamed Hugging Face encoders work, and the log says `OpenVINO model loaded`. The text of
  `small` matches the CPU build for 99.66% of its words on the CPU (1166 words in both) and 96.7%
  on the GPU. The GPU differs more, probably from fp16 arithmetic.
- The first run on a device is slower to load (5.5 s for `large-v3-turbo` on the GPU against
  1.2 s without OpenVINO) because OpenVINO compiles the model for it.

### Package size
| | |
|---|---|
| Unpacked | 282 MB |
| `.tar.gz` | 97 MB |
| Intel NPU compiler | 137 MB of those |
| CPU plugin, GPU plugin, core | 57, 38 and 18 MB |

### Encoder sizes (fp16, from Hugging Face)
`tiny.en` 16 MB, `small` 172 MB, `large-v3-turbo` 1.27 GB.

### Intel Core Ultra 7 258V (Arc 140V GPU and NPU)
2026-11-30, Fedora, the Linux OpenVINO build from the Engine Binaries workflow. The first 7
minutes of the same audio, VAD on, beam size 5. Warm RTF.

| Model | Device | Threads | RTF (warm) |
|---|---|---|---|
| small | CPU | 8 | 0.199 |
| small | OpenVINO, CPU | 4 | 0.189 |
| small | OpenVINO, NPU | 4 | 0.206 |
| small | OpenVINO, GPU (Arc 140V) | 4 | 0.135 |
| large-v3-turbo | CPU | 8 | 0.481 |
| large-v3-turbo | OpenVINO, GPU (Arc 140V) | 8 | 0.132 |

- The GPU is 1.5 times faster than the CPU with `small` and 3.6 times with `large-v3-turbo`, so
  `large-v3-turbo` on the GPU costs about the same as `small`.
- The CPU and the NPU gain nothing with `small`. The NPU took as long as the CPU to load, so it
  may have fallen back to the CPU; the server log was not checked.
- Loading `large-v3-turbo` takes 3.5 s with OpenVINO on the GPU against 1.1 s without.

### Not measured
The NPU log, the CPU and the NPU with 8 threads, and Windows.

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
