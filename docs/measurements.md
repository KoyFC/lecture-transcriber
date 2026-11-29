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

## Not measured yet
Windows; larger models; the peak during a long transcription; the window and the engine together.

## Reproduce
```bash
cd packages/app/src/lecture_transcriber_app
uv run pyside6-deploy -c ../../pysidedeploy.spec --no-install --no-warn -f
cd ../../../..
uv run python tools/measure_footprint.py size "packages/app/dist/Lecture Transcriber.dist"
uv run python tools/measure_footprint.py ram 8 "packages/app/dist/Lecture Transcriber.dist/main.bin"
```
