# SMC-Net

An experimental lecture-video codec that stores slide plates, speaker anchors and audio in a self-contained `.smc` package.

## Current status

The encoder design is documented in [docs/encoder-design.md](docs/encoder-design.md). The v1 manifest validator, media normalizer and fixed-anchor ZIP encoder are implemented. MP4 reconstruction remains to be implemented.

Run the validator tests with `python -m unittest discover -s tests`.

## References

- [Architecture proposal](concept-files/Hybrid_Codec_Architecture.pdf)
- [Technical plan](concept-files/SMC-Net%20Architecture%20and%20Technical%20Plan.pdf)
- [Beginner guide](concept-files/SMC-Net%20Beginner%20Build%20Guide.pdf)

## Encode a local lecture

```text
python -m smc encode lecture.mp4 -o lecture.smc --roi 960,504,288,162
```

FFmpeg and FFprobe must be on PATH or supplied with `--ffmpeg` and `--ffprobe`. The ROI uses coordinates in the normalized 1280×720 image. It must cover a blank slide region. The default fill is white, and `--slide-color` accepts a six-digit RGB value. The command prints a JSON byte and timing report.
