# Build whisper-server for Windows.
# Usage: engine/build-windows.ps1 -Variant <cpu|vulkan|cuda> -Source <whisper.cpp dir> -Out <output dir>
param(
    [Parameter(Mandatory)][ValidateSet('cpu', 'vulkan', 'cuda')][string]$Variant,
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][string]$Out
)
$ErrorActionPreference = 'Stop'
$Source = (Resolve-Path $Source).Path
$build = Join-Path $Source "build-$Variant"
$version = @{}
Get-Content (Join-Path $PSScriptRoot 'WHISPER_CPP_VERSION') | ForEach-Object {
    $k, $v = $_ -split '=', 2; $version[$k] = $v
}

$flags = @(
    '-DWHISPER_BUILD_SERVER=ON', '-DWHISPER_BUILD_EXAMPLES=ON', '-DWHISPER_BUILD_TESTS=OFF',
    '-DGGML_NATIVE=OFF', '-DGGML_BACKEND_DL=ON', '-DGGML_CPU_ALL_VARIANTS=ON', '-DBUILD_SHARED_LIBS=ON'
)
switch ($Variant) {
    'vulkan' { $flags += '-DGGML_VULKAN=ON' }
    'cuda' { $flags += '-DGGML_CUDA=ON', '-DCMAKE_CUDA_ARCHITECTURES=75;80;86;89;120' }
}

cmake -S $Source -B $build -A x64 @flags
if ($LASTEXITCODE -ne 0) { throw 'cmake configure failed' }
cmake --build $build --config Release --target whisper-server -j
if ($LASTEXITCODE -ne 0) { throw 'cmake build failed' }

if (Test-Path $Out) { Remove-Item -Recurse -Force $Out }
New-Item -ItemType Directory -Force $Out | Out-Null
$bin = Join-Path $build 'bin\Release'
Copy-Item (Join-Path $bin 'whisper-server.exe') $Out
Copy-Item (Join-Path $bin '*.dll') $Out
if ($Variant -eq 'cuda') {
    $cudaBin = Join-Path $env:CUDA_PATH 'bin'
    foreach ($name in 'cudart64_12.dll', 'cublas64_12.dll', 'cublasLt64_12.dll') {
        Copy-Item (Join-Path $cudaBin $name) $Out
    }
    "This package redistributes NVIDIA CUDA Runtime and cuBLAS libraries under the`nNVIDIA CUDA Toolkit EULA (redistributable files): https://docs.nvidia.com/cuda/eula/" |
        Set-Content (Join-Path $Out 'NOTICE-CUDA.txt')
}
Copy-Item (Join-Path $Source 'LICENSE') (Join-Path $Out 'LICENSE-whisper.cpp')
@{
    whisper_cpp_tag = $version['tag']; whisper_cpp_commit = $version['commit']
    variant = $Variant; platform = 'windows-x86_64'; cmake_flags = ($flags -join ' ')
} | ConvertTo-Json | Set-Content (Join-Path $Out 'BUILD_INFO.json')
Write-Host "built $Variant into $Out"
