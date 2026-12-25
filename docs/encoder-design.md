# Encoder design

## Scope and decisions

The encoder turns a lecture recording into a self-contained package. Begin with one speaker, a fixed webcam overlay, a clean static slide and recorded audio. Support 10-second clips first, then 30–60 seconds with slide changes. All proposed thresholds and resource figures below are starting settings to measure.

The [technical plan](../concept-files/SMC-Net%20Architecture%20and%20Technical%20Plan.pdf) and [beginner guide](../concept-files/SMC-Net%20Beginner%20Build%20Guide.pdf) define the first implementation. The [architecture proposal](../concept-files/Hybrid_Codec_Architecture.pdf) defines the later research target.

## Models and tools

| Stage | Initial choice | When to enable |
| --- | --- | --- |
| Media I/O | FFmpeg and FFprobe, Python subprocess | Baseline |
| Images | OpenCV, NumPy, WebP | Baseline |
| Slide cuts | Manual frame boundaries, then image difference outside ROI; PySceneDetect ContentDetector as a candidate detector | Slide-change milestone |
| Speaker ROI | Explicit pixel rectangle, then Ultralytics `yolov8n.pt` person detections with temporal smoothing | Moving-speaker experiment |
| Anchor selection | Fixed every 30 frames, then crop difference, then `openai/clip-vit-base-patch32` cosine similarity | Adaptive experiment |
| Speech | Original AAC, then faster-whisper `small` with `word_timestamps=True` | Transcript experiment |
| Summary | `Qwen/Qwen2-VL-2B-Instruct` on representative frames | Optional, off by default |
| Packaging | ZIP with `manifest.json` for v1, then MessagePack + Zstandard as a separately versioned experiment | Measure both |

YOLO person boxes can miss webcam boundaries or include the background. Keep a manually supplied ROI as the baseline and check detections visually. CLIP similarity is not a reliable detector of small text changes or fine gestures. Use pixel differences and optionally OCR alongside it.

Model references: [YOLOv8](https://docs.ultralytics.com/models/yolov8), [CLIP weights](https://huggingface.co/openai/clip-vit-base-patch32), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Qwen2-VL weights](https://huggingface.co/Qwen/Qwen2-VL-2B-Instruct). Record exact package versions and model revisions when running experiments.

## Hardware and execution

The local GPU reports an RTX 3050 Laptop GPU with 6 GB VRAM. RAM and CPU details could not be queried in this environment. The baseline needs no GPU. Aim for 16 GB system RAM and enough scratch disk for normalized media and cached weights. Stream frames rather than retaining a whole clip in memory.

For the 6 GB GPU, run one model at a time and release it between stages. Start Whisper on CPU with INT8 or CUDA with FP16 if available. Try CLIP and YOLO separately, measuring peak memory. Keep Qwen off locally until its memory use is measured; use CPU or a larger GPU if needed. A 16 GB GPU is a comfortable experiment target, subject to model precision and image size. Keep model download time separate from inference time.

For each GPU pass, record peak VRAM and release model and tensor references in a `finally` block. For PyTorch stages, synchronize before recording the peak, reset peak counters before the next pass, and call `torch.cuda.empty_cache()` after releasing references. This only frees unused PyTorch cached memory. Faster-whisper uses CTranslate2, so release its resources separately or run it in a short-lived subprocess. Record device-wide memory when available to capture non-PyTorch allocations. Apply this sequence to YOLO, CLIP, Whisper and gated Qwen passes.

## Encoding flow

1. Probe input streams, dimensions, duration and start timestamps. Normalize to 1280×720, square pixels and constant 30 fps. Preserve the full image aspect ratio with padding when needed. Align audio to normalized frame 0 and keep AAC for the baseline. Extract mono 16 kHz WAV only for ASR. Derive frame count from normalized video.
2. Validate `[x,y,width,height]` in normalized pixel coordinates. Start with the guide's `[960,504,288,162]` example only when it matches the recording. Obtain a clean slide export or fill the ROI with the known background color when the covered area is blank. If text is occluded, use a clean frame or source slide and flag unresolved regions.
3. Save the first slide as WebP. Later, save a new plate at each confirmed slide boundary. Ignore the webcam region in comparisons. Check small text changes using a local difference or OCR and retain a full-frame fallback for uncertain overlaps.
4. Save speaker crops at frame 0, every 30 frames and the final frame, deduplicating coincident indices. For adaptive sampling, inspect candidates every 3 frames, compare with the last stored crop and save on sufficient change or a maximum gap. Preserve cut boundaries and do not interpolate across them.
5. For CLIP, compare L2-normalized image embeddings of speaker crops with the last saved crop. Trial cosine thresholds are 0.96 (high fidelity), 0.92 (balanced), 0.86 (low bandwidth). Save when similarity falls below the threshold or the maximum gap is reached. Tune on separate clips and freeze settings before evaluation. Use a separate slide-change gate.
6. Optionally transcribe the aligned WAV with word timestamps. Preserve original audio in the baseline and keep transcript generation independent of audio playback. For summaries, pass 1–2 representative frames per slide segment to Qwen and store topic and time range. Treat generated descriptions as approximate.
7. Write the manifest and referenced assets into a temporary package beside the destination. Close and validate the package, then atomically replace the destination. Report total bytes, per-track bytes, archive overhead, encode time, device and peak memory where measured. Record model startup separately from inference. Clean up temporary files on failure.

## Baseline and experiment boundaries

- The v1 acceptance path uses ZIP/JSON, a fixed ROI, WebP, and original audio. It requires no model downloads or GPU. Retain the original AAC stream when compatible and aligned, otherwise explicitly record any re-encoding. The ASR WAV is a temporary intermediate.
- Count stored audio bytes separately. At 64 kbit/s, 30 seconds of audio is approximately 240 kB before container overhead. The proposal's 185 kB total is a hypothesis to test, not a baseline requirement.
- Include the final frame in fixed and adaptive schedules and mark scene boundaries. For a 300-frame clip the final anchor is frame 299.
- Run optional model passes sequentially and release their resources before loading the next model. Qwen summaries are disabled by default and never required for playback. Treat generated metadata as approximate.
- MessagePack/Zstandard is a separately versioned experiment. The reader must dispatch v1 ZIP packages to the v1 reader. Compare complete package sizes using the same assets, reporting `audio.m4a` separately from slide and anchor bytes in both formats.

## Package contract

Version 1 uses ZIP/JSON. `manifest.json` contains `version`, `width`, `height`, `fps`, `frame_count`, `slide`, `speaker_box`, `anchors` and `audio`. Dimensions and frame count must be positive integers and fps must be 30. Each anchor has an integer `frame` and a `file` name. Anchors must be non-empty, sorted and unique, start at 0 and end at `frame_count - 1`. The speaker rectangle has nonnegative integer coordinates and positive integer dimensions and must fit within the frame. The slide, audio and every anchor file must exist in the archive and have positive byte sizes. Validate these rules before publishing the ZIP. The duration is `frame_count / fps`. Optional `duration_s` must agree within 1 ns. Unknown optional fields are ignored and unsupported versions are rejected.

Example

```json
{
  "version": 1, "width": 1280, "height": 720, "fps": 30,
  "frame_count": 300, "slide": "slide.webp",
  "speaker_box": [960, 504, 288, 162],
  "anchors": [{"frame": 0, "file": "speaker_000.webp"}, {"frame": 299, "file": "speaker_010.webp"}],
  "audio": "audio.m4a"
}
```

The example abbreviates the anchor list. Version 2 can introduce `slides` with start frames, per-anchor boxes, transcript words and summaries. Keep a v1 reader. Specify the MessagePack binary fields and Zstandard framing before implementing a new container version. A decoder must be able to reconstruct from the package alone.

## Media normalizer

`smc.media.normalize_media(source, output_dir, asr=False)` probes the source, writes a video-only `normalized.mp4` and aligned `audio.m4a`, and returns their paths and the measured frame count. With `asr=True` it also writes `audio.wav` at 16 kHz mono. The current implementation re-encodes AAC to align and pad audio. It requires FFmpeg with libx264 and FFprobe on PATH, or explicit executable paths.

Run the synthetic integration tests with `python -m unittest discover -s tests`. They use PATH by default and can also read `SMC_FFMPEG` and `SMC_FFPROBE` executable paths. Tests requiring the tools are skipped when they are absent.

## Fixed-anchor encoder

`smc.encode.encode` builds the slide plate by filling the manually supplied webcam rectangle with a solid color. Use it only when that rectangle covers a blank, uniform part of the slide. The encoder stores WebP crops at frame 0, every 30 frames and the last frame. It validates the manifest and publishes the ZIP after writing it. The CLI reports slide, anchor, audio, manifest and ZIP overhead bytes separately.

The baseline re-encodes audio to AAC at a target 128 kbit/s and 48 kHz for alignment. Record these settings and actual audio bytes in benchmarks. For an untouched comparison when the source contains AAC, extract it with `ffmpeg -i lecture.mp4 -map 0:a:0 -c:a copy source_audio.m4a` and record its size and timing separately. Use the same audio representation across compared video methods where possible.

## Hold decoder

`python -m smc decode lecture.smc -o reconstructed.mp4` loads the v1 manifest and images, holds each crop until the next anchor and streams RGB frames to FFmpeg. It copies the packaged audio into the MP4 and verifies frame count, dimensions, frame rate and readable audio. The output report includes elapsed time and stream metadata. The Python `FrameInterpolator` protocol provides a future extension point. Hold is the only CLI mode.

The decoder currently targets trusted local packages. It reads named assets directly from the ZIP and stages the audio and output in a temporary directory. Path-traversal protection and adversarial archive tests remain unimplemented.

## Multi-slide experiment

The experimental v2 container starts with `SMC2` followed by Zstandard-compressed MessagePack. The payload contains a `manifest` object and an `assets` map of names to binary data. The manifest adds a `slides` list of `{frame, file}` entries starting at frame 0. The encoder stores speaker anchors immediately before and at each slide boundary. The reader accepts both v1 ZIP/JSON and v2. V2 reports logical uncompressed asset bytes and a signed container size delta because compression spans the payload.

Use `--slide-frames 0,450,900` for manually checked boundaries or `--detect-slides` for a thumbnail-difference heuristic that excludes the webcam ROI. The detector may miss small text edits or flag animations. Review the detected boundaries and use manual frames for final comparisons. The solid-color ROI fill assumption applies to every slide.

The local benchmark command normalizes the source, checks frame counts, and encodes H.264 CRF 23 and H.265 CRF 28 with the exact packaged AAC stream. It records actual bytes and timings. These CRF values do not guarantee matched size or quality. Tune the baselines and assess text readability and motion on held-out lecture clips before drawing conclusions.

### Synthetic smoke benchmark

A 30-second, 900-frame synthetic clip with three color plates and a static speaker rectangle produced a 488,820-byte v2 SMC package. Logical asset sizes were 486,393 audio bytes, 5,732 slide bytes, 12,820 anchor bytes and 1,337 MessagePack manifest bytes. The signed container size delta after compression and framing was −17,462 bytes. The matched-audio H.264 and H.265 outputs were 557,338 and 593,534 bytes respectively. SMC decode took 3.39 seconds on this machine. The source was 640×360 and synthetic, so these figures do not establish a compression or visual-quality advantage on real lectures. The report and baseline videos are in `outputs/multislide-demo/baselines/` locally.

## Validation and milestones

1. Round trip a 10-second static-slide clip. Check 300 frames, 30 fps, readable slide, correct placement and complete audio in a clean folder.
2. Add manually marked slide changes, then automatic detection. Check exact boundary frames and equations.
3. Compare hold and RIFE reconstruction using identical anchors. Keep real endpoints and measure decode time.
4. Compare fixed and adaptive anchors at similar actual package sizes. Inspect brief gestures and record missed changes.
5. Evaluate Whisper, TTS and lip synchronization as separate experiments. Check numbers and names by listening.

Benchmark against H.264 and H.265 using the same source, resolution, duration and frame rate. Record actual bytes, bitrate, encode/decode time, hardware, slide OCR and visible motion errors. The proposal's 185 KB for 30 seconds is an estimate. Original audio alone may exceed this budget. Report measured results and failures across held-out clips.
