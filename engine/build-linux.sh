#!/usr/bin/env bash
# Build whisper-server for Linux.
# Usage: engine/build-linux.sh <cpu|vulkan|cuda> <whisper.cpp source dir> <output dir>
set -euo pipefail

variant="${1:?variant: cpu|vulkan|cuda}"
src="$(cd "${2:?whisper.cpp source dir}" && pwd)"
out="${3:?output dir}"
build="$src/build-$variant"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$here/WHISPER_CPP_VERSION"

flags=(
  -DCMAKE_BUILD_TYPE=Release
  -DWHISPER_BUILD_SERVER=ON -DWHISPER_BUILD_EXAMPLES=ON -DWHISPER_BUILD_TESTS=OFF
  -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON -DGGML_CPU_ALL_VARIANTS=ON -DBUILD_SHARED_LIBS=ON
  -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON "-DCMAKE_INSTALL_RPATH=\$ORIGIN"
)
case "$variant" in
  cpu) ;;
  vulkan) flags+=(-DGGML_VULKAN=ON) ;;
  cuda) flags+=(-DGGML_CUDA=ON "-DCMAKE_CUDA_ARCHITECTURES=75;80;86;89;120") ;;
  *) echo "unknown variant: $variant" >&2; exit 2 ;;
esac

cmake -S "$src" -B "$build" -G Ninja "${flags[@]}"
cmake --build "$build" --target whisper-server -j

rm -rf "$out"; mkdir -p "$out"
cp "$build/bin/whisper-server" "$out/"
cp -a "$build"/bin/*.so* "$out/"
if [ "$variant" = cuda ]; then
  cuda_lib="${CUDA_PATH:-/usr/local/cuda}/lib64"
  cp -aL "$cuda_lib"/libcudart.so.12 "$cuda_lib"/libcublas.so.12 "$cuda_lib"/libcublasLt.so.12 "$out/"
  cat > "$out/NOTICE-CUDA.txt" <<'NOTICE'
This package redistributes NVIDIA CUDA Runtime and cuBLAS libraries under the
NVIDIA CUDA Toolkit EULA (redistributable files): https://docs.nvidia.com/cuda/eula/
NOTICE
fi
cp "$src/LICENSE" "$out/LICENSE-whisper.cpp"
cat > "$out/BUILD_INFO.json" <<JSON
{"whisper_cpp_tag": "$tag", "whisper_cpp_commit": "$commit", "variant": "$variant", "platform": "linux-x86_64", "cmake_flags": "${flags[*]}"}
JSON
echo "built $variant into $out"
