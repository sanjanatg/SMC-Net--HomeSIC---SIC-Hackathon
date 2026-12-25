# SMC-Net

An experimental lecture-video codec that stores slide plates, speaker anchors and audio in a self-contained `.smc` package.

## Current status

The encoder design is documented in [docs/encoder-design.md](docs/encoder-design.md). The v1 manifest validator is implemented in `smc/manifest.py`. Media encoding and decoding remain to be implemented. The first milestone is a 10-second, 720p, 30 fps round trip using a fixed webcam rectangle and original audio.

Run the validator tests with `python -m unittest discover -s tests`.

## References

- [Architecture proposal](concept-files/Hybrid_Codec_Architecture.pdf)
- [Technical plan](concept-files/SMC-Net%20Architecture%20and%20Technical%20Plan.pdf)
- [Beginner guide](concept-files/SMC-Net%20Beginner%20Build%20Guide.pdf)

## Planned CLI

```text
python -m smc encode lecture.mp4 -o lecture.smc --roi 960,504,288,162
python -m smc inspect lecture.smc
python -m smc decode lecture.smc -o reconstructed.mp4 --motion hold
```

These commands are planned interfaces and are not implemented yet.
