# Local motion evaluation

The optional RIFE backend uses the [RIFE NCNN Vulkan runtime](https://github.com/nihui/rife-ncnn-vulkan) with a v4 model. The tested runtime and v4.6 weights came from the [published Windows mirror](https://huggingface.co/FatalErrorVXD/ltx-desktop-assets/tree/main/tools). They are kept outside Git in the local cache. Supply your own local executable and model paths on another machine.

```powershell
python -m smc decode lecture.smc -o rife.mp4 --mode rife --rife-exe PATH_TO_EXE --rife-model PATH_TO_MODEL
python -m smc compare-motion lecture.smc -o outputs/motion --rife-exe PATH_TO_EXE --rife-model PATH_TO_MODEL
```

The comparison decodes the same package twice and writes both videos, a JSON report, and slide and speaker contact sheets. Decode time includes output encoding and verification. GPU memory is sampled with `nvidia-smi` and includes other applications. Vulkan and NVIDIA device indices can differ on multi-GPU systems.

V2 slide boundaries and optional `--shot-cuts 120,245` place adjacent anchors on both sides of each cut. This prevents interpolation across those boundaries. V1 has no cut metadata. Mark additional speaker cuts when encoding v2. The NCNN backend batches each interval in a separate process, so startup contributes to the measured time.

## Smoke results

On the RTX 3050 Laptop GPU, the same 30-second synthetic package produced these results.

| Mode | Decode time | Throughput | Peak device memory |
| --- | ---: | ---: | ---: |
| Hold | 3.47 s | 259.3 fps | 341 MiB |
| RIFE | 8.38 s | 107.4 fps | 443 MiB |

The synthetic speaker rectangle was static. On a separate 3-second moving-pattern test, hold took 0.97 s and RIFE took 10.96 s. Mean speaker change at anchor boundaries fell from 17.51 to 2.77 pixel levels. First-frame slide edge energy was nearly identical. These are diagnostic proxies and the moving pattern contains a clock that can warp under interpolation.

Reports and videos are in `outputs/multislide-demo/motion-comparison/` and `outputs/motion-demo/comparison/` on the test machine. A real lecture and human review are still needed to assess gestures, text legibility, seams and identity stability.

For codec comparisons, pass `--encode-report report.json` to `benchmark` after saving the encoder's JSON stdout. The report records FFmpeg arguments, version, audio bitrate and separate baseline timings. CRF settings do not guarantee matched size or quality.
