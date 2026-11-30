# Test data

`jfk.wav`: an 11 second excerpt of John F. Kennedy's 1961 inaugural address (US federal
government work, public domain), 16 kHz mono. Taken from the `samples` folder of
[whisper.cpp](https://github.com/ggml-org/whisper.cpp) (MIT).

`vulkan_devices.log` is the device list printed by the Vulkan build of `whisper-server` v1.9.6
on a laptop with an Intel iGPU (device 0) and an NVIDIA RTX 3060 (device 1).

`cuda_devices.log` is the device list printed by the CUDA build of `whisper-server` v1.9.6 on the
same laptop (NVIDIA RTX 3060, compute capability 8.6).
