# Supplied recording evaluation

The supplied 47.45-second 1080p screen recording contains a full-screen talking head, changing captions and a timestamp. It has no slide deck or fixed webcam inset. The test used a large normalized ROI of `[250,100,1010,610]` to include the face and captions, with one static plate. This is a talking-head stress test of the lecture codec.

## Results

The normalized output has 1,421 frames at 1280×720 and 30 fps, lasting 47.37 seconds. Both motion modes used the same 2,180,461-byte v2 package. Its logical audio size was 764,645 bytes, slide 34,592 bytes and anchors 1,421,828 bytes. MessagePack/Zstandard compresses the combined payload, so these logical sizes do not sum to the file size.

| Method | File bytes | Reconstruction time | Peak device memory |
| --- | ---: | ---: | ---: |
| SMC hold | 2,180,461 | 8.52 s | 865 MiB |
| SMC RIFE | 2,180,461 | 272.15 s | 1,069 MiB |
| H.264 CRF 23 | 4,222,517 | — | — |
| H.265 CRF 28 | 2,146,769 | — | — |

SMC reconstruction includes writing and verifying an MP4. RIFE throughput was 5.22 fps versus 166.83 fps for hold. Memory is sampled device-wide with `nvidia-smi`, including other applications. GPU indices can differ between Vulkan and NVIDIA tools.

The H.264/H.265 baselines used the medium preset, GOP limit 250 and the same packaged AAC stream at approximately 127 kbit/s. Their video encode times were 5.19 s and 32.75 s respectively. SMC encoding took 26.35 s. The CRF settings were not tuned to equal quality or file size.

For context, decoding the completed MP4 files to a null sink took 0.48 s (hold), 0.52 s (RIFE), 0.53 s (H.264) and 1.01 s (H.265). These playback-decode timings exclude SMC reconstruction.

## Visual review

Mean speaker pixel change at anchor boundaries was 8.57 for hold and 0.86 for RIFE. RIFE reduced abrupt jumps in this proxy. The contact sheet shows ghosted caption text at an interpolated midpoint. There are no slides to assess for text fidelity. A real slide-and-webcam recording is still needed to evaluate slide changes, ROI occlusion and gesture quality.

Keep hold as the default for this clip. RIFE was about 32× slower for reconstruction and introduced visible caption distortion. The package was slightly larger than the H.265 baseline.

Local outputs are under `outputs/real-lecture/`. The `comparison` directory contains both MP4s, contact sheets and the motion report. The `baselines` directory contains the codec outputs and exact FFmpeg arguments. `playback-decode.json` records the separate playback timing run. The source and generated media remain local.
