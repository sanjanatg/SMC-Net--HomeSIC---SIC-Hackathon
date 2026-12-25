# SMC-Net

An experimental lecture-video codec that stores slide plates, speaker anchors and audio in a self-contained `.smc` package.

## Current status

The encoder design is documented in [docs/encoder-design.md](docs/encoder-design.md). The v1 manifest validator, media normalizer, fixed-anchor ZIP encoder and hold-based MP4 decoder are implemented.

Run the validator tests with `python -m unittest discover -s tests`.

## References

- [Architecture proposal](concept-files/Hybrid_Codec_Architecture.pdf)
- [Technical plan](concept-files/SMC-Net%20Architecture%20and%20Technical%20Plan.pdf)
- [Beginner guide](concept-files/SMC-Net%20Beginner%20Build%20Guide.pdf)

## Encode a local lecture

```text
python -m smc encode lecture.mp4 -o lecture.smc --roi 960,504,288,162
python -m smc decode lecture.smc -o reconstructed.mp4
python -m smc encode lecture.mp4 -o slides.smc --roi 960,504,288,162 --slide-frames 0,450,900
python -m smc encode lecture.mp4 -o slides.smc --roi 960,504,288,162 --detect-slides
python -m smc benchmark lecture.mp4 slides.smc -o outputs/benchmark
python -m smc compare-motion slides.smc -o outputs/motion --rife-exe PATH_TO_EXE --rife-model PATH_TO_RIFE_V4_MODEL
```

FFmpeg and FFprobe must be on PATH or supplied with `--ffmpeg` and `--ffprobe`. The ROI uses coordinates in the normalized 1280×720 image. It must cover a blank slide region. The default fill is white, and `--slide-color` accepts a six-digit RGB value. The command prints a JSON byte and timing report.

Install the decoder dependency with `python -m pip install -r requirements.txt`. The decoder holds each saved speaker crop until the next anchor and prints verified stream metadata and elapsed time. Run tests with `python -m pytest -q` when pytest and FFmpeg are installed.

Multi-slide encoding uses the experimental v2 MessagePack/Zstandard format. Supply exact slide start frames or try the thumbnail-difference detector and review its cuts. The benchmark writes H.264/H.265 MP4s and a JSON report using the same packaged AAC stream.

For local RIFE comparison, supply a compatible NCNN Vulkan executable and v4 model directory. See [motion evaluation](docs/motion-evaluation.md). The default decoder remains hold-based.
