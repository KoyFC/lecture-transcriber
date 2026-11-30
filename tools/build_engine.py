"""Build whisper-server for the current platform.

Usage: python tools/build_engine.py <cpu|vulkan|cuda|openvino> <whisper.cpp dir> <output dir>

The openvino variant needs the OpenVINO archive extracted and its ``setupvars`` script sourced
(it sets ``INTEL_OPENVINO_DIR``).
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
VERSION_FILE = Path(__file__).resolve().parents[1] / "engine" / "WHISPER_CPP_VERSION"

COMMON_FLAGS = [
    "-DCMAKE_BUILD_TYPE=Release",
    "-DWHISPER_BUILD_SERVER=ON",
    "-DWHISPER_BUILD_EXAMPLES=ON",
    "-DWHISPER_BUILD_TESTS=OFF",
    "-DGGML_NATIVE=OFF",
    "-DGGML_BACKEND_DL=ON",
    "-DGGML_CPU_ALL_VARIANTS=ON",
    "-DBUILD_SHARED_LIBS=ON",
    "-G",
    "Ninja",  # on Windows too, so that ccache works (Visual Studio generators do not support it)
]
if not WINDOWS:
    COMMON_FLAGS += ["-DCMAKE_BUILD_WITH_INSTALL_RPATH=ON", "-DCMAKE_INSTALL_RPATH=$ORIGIN"]
BACKEND_FLAGS = {
    "cpu": [],
    "vulkan": ["-DGGML_VULKAN=ON"],
    "cuda": ["-DGGML_CUDA=ON", "-DCMAKE_CUDA_ARCHITECTURES=75;86;89"],
    "openvino": ["-DWHISPER_OPENVINO=ON"],
}
CUDA_LIBRARIES = (
    ["cudart64_*.dll", "cublas64_*.dll", "cublasLt64_*.dll"]
    if WINDOWS
    else ["libcudart.so.*", "libcublas.so.*", "libcublasLt.so.*"]
)
CUDA_NOTICE = (
    "This package redistributes NVIDIA CUDA Runtime and cuBLAS libraries under the NVIDIA CUDA\n"
    "Toolkit EULA (redistributable files): https://docs.nvidia.com/cuda/eula/\n"
)


def copy_cuda_libraries(out: Path) -> None:
    """Copy the CUDA runtime libraries, wherever this toolkit layout keeps them."""
    root = Path(os.environ.get("CUDA_PATH") or Path(shutil.which("nvcc") or "").parents[1])
    for pattern in CUDA_LIBRARIES:
        candidates = [p for p in root.rglob(pattern) if "stubs" not in p.parts]
        if not candidates:
            sys.exit(f"error: {pattern} not found under {root}")
        # The shortest name is the soname (libcudart.so.13), not the full version.
        library = min(candidates, key=lambda p: len(p.name))
        shutil.copy(library, out / library.name)  # copies the file a symlink points to
    (out / "NOTICE-CUDA.txt").write_text(CUDA_NOTICE, encoding="utf-8")


def copy_openvino_libraries(out: Path) -> None:
    """Copy the OpenVINO runtime (core, CPU, GPU and NPU plugins, IR reader, TBB)."""
    root = Path(os.environ["INTEL_OPENVINO_DIR"]) / "runtime"
    if WINDOWS:
        lib, tbb = root / "bin" / "intel64" / "Release", root / "3rdparty" / "tbb" / "bin"
        libraries = [lib / "openvino.dll", lib / "openvino_ir_frontend.dll", tbb / "tbb12.dll"]
        plugins = lib.glob("openvino_intel_*.dll")
    else:
        lib, tbb = root / "lib" / "intel64", root / "3rdparty" / "tbb" / "lib"
        sonames = [
            min(folder.glob(pattern), key=lambda p: len(p.name))  # not the full version
            for folder, pattern in [
                (lib, "libopenvino.so.*"),
                (lib, "libopenvino_ir_frontend.so.*"),
                (tbb, "libtbb.so.*"),
            ]
        ]
        libraries, plugins = sonames, lib.glob("libopenvino_intel_*.so")
    for library in [*libraries, *plugins]:
        shutil.copy(library, out / library.name)  # copies the file a symlink points to
    shutil.copy(root.parent / "docs" / "licensing" / "LICENSE", out / "LICENSE-openvino.txt")


def main() -> None:
    variant, source, out = sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3])
    version = dict(line.split("=", 1) for line in VERSION_FILE.read_text().split())
    build = source / f"build-{variant}"
    flags = COMMON_FLAGS + BACKEND_FLAGS[variant]

    subprocess.run(["cmake", "-S", source, "-B", build, *flags], check=True)
    subprocess.run(
        ["cmake", "--build", build, "--config", "Release", "--target", "whisper-server", "-j"],
        check=True,
    )

    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(build / "bin", out, symlinks=True)
    shutil.copy(source / "LICENSE", out / "LICENSE-whisper.cpp")
    if variant == "cuda":
        copy_cuda_libraries(out)
    if variant == "openvino":
        copy_openvino_libraries(out)
    info = {
        "whisper_cpp_tag": version["tag"],
        "whisper_cpp_commit": version["commit"],
        "variant": variant,
        "platform": sys.platform,
        "cmake_flags": flags,
    }
    (out / "BUILD_INFO.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(f"built {variant} into {out}")


if __name__ == "__main__":
    main()
