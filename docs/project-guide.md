# Project guide

## What the codec does

A conventional video file carries a sequence of compressed pictures. SMC-Net exploits the structure of a slide lecture. A slide often remains still while the speaker moves inside a small region. The encoder stores a slide plate when it changes, captures selected speaker crops and retains aligned audio. The decoder overlays the crops on the appropriate slide and writes an MP4.

## Pipeline

1. FFprobe inspects the source. FFmpeg normalizes video to 1280Ãƒâ€”720 at 30 fps and aligns the audio.
2. A fixed ROI identifies the speaker. Manual boundaries or a thumbnail difference detector identify slide changes.
3. The adaptive gate compares each speaker thumbnail with the last selected anchor. RGB difference is the default. Optional local CLIP embeddings provide a cosine similarity gate. Endpoints and both sides of slide or shot boundaries are preserved.
4. Optional word timestamps and slide topics are imported or generated with local Whisper and Qwen2-VL. The metadata supports inspection and indexing.
5. A single-slide package may use ZIP/JSON v1. Multi-slide packages use MessagePack/Zstandard v2. Both contain the assets needed for reconstruction.
6. Hold reconstruction repeats the latest crop. Optional RIFE estimates intermediate crops between anchors. FFmpeg muxes the original aligned AAC and checks stream properties.

## Changes made

- Added adaptive anchor selection with high, balanced and low profiles, optional local CLIP, and preserved boundaries.
- Added validated timed dialogue and summaries, local Whisper transcription and optional Qwen slide topics.
- Added package inspection, configurable AAC bitrate and slide WebP quality.
- Added a reproducible synthetic demo and tests for timing validation and an end-to-end adaptive round trip.
- Retained the original fixed-anchor path, existing benchmarks and optional RIFE backend.

## Measured demo

The bundled generator creates a four-second synthetic clip with two slides, a moving avatar and a tone. With balanced selection, 24 kbps AAC and WebP quality 90, one local run produced a 60,591-byte package containing nine speaker anchors. The reconstructed video had 120 frames at 1280Ãƒâ€”720, 30 fps, and four seconds of AAC audio. Encoding took approximately 2.73 s and decoding 1.68 s on the test machine. Timings vary by machine.

The source was 56,667 bytes. The slide payload alone was 35,594 bytes before container compression. The matched-audio benchmark produced 51,943 bytes for H.264 and 46,550 bytes for H.265. SMC was larger in this example. CRF values do not guarantee equal perceptual quality.

## Validation and limitations

The local test run passed 28 tests and 43 subtests. One RIFE integration test was skipped because its external runtime and model were unavailable. The optional CLIP, Whisper and Qwen paths require separately supplied weights and were not exercised with real models in this environment.

The fixed ROI assumes a stable camera layout and blank slide area. Automatic slide detection can miss small edits or flag animations. Hold mode can look jerky. RIFE can create artifacts. The system retains recorded audio, so it does not synthesize speech or refine mouth motion. It has no YOLO detector or conditional diffusion backend. The 185 KB architecture estimate and claimed savings require validation on representative 30Ã¢â‚¬â€œ60 second recordings.

For a fair evaluation, record the ROI, slide boundaries, profile, audio bitrate and image quality. Compare size, encoding and decoding time, slide readability, motion continuity and audiovisual sync. Review source and reconstructed clips side by side. The benchmark reports size and timing. The evaluate command additionally reports slide MAE and PSNR, speaker MAE and the error in consecutive speaker change magnitudes at 320×180. These are pixel-based proxies and do not measure OCR, LPIPS, ArcFace or lip-sync accuracy.

## Inspect the demo

Run `python -m smc inspect outputs/demo/demo.smc -o outputs/demo/inspection.json`. Open `ui/index.html` and choose Load inspection to view anchor and slide markers and timed topics. Load `outputs/demo/benchmark/benchmark.json` with Load JSON after running the benchmark.

The synthetic demo measured slide PSNR of 48.92 dB, slide MAE of 0.25 and speaker temporal change error of 1.34 on the 0–255 scale. These values apply only to the generated clip.
