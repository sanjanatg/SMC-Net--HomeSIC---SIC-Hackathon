# SMC-Net · Team HomeSic

An experimental semantic media codec for the Samsung Innovation Campus GenAI Hackathon, Problem 3. The goal is to preserve a lecture's meaning and continuity using selected visual references and timing information.

## Current implementation

- Local FFmpeg normalization, fixed speaker crops, slide detection and v1 ZIP/JSON or experimental v2 MessagePack/Zstandard packaging.
- Hold reconstruction and optional local RIFE interpolation.
- H.264/H.265 benchmarks, byte accounting and motion comparisons.
- [Visual inspector](ui/index.html) and [recording checklist](docs/slide-webcam-checklist.md).

The current package primarily stores images and AAC. Timestamped dialogue, semantic events and event-aware selection are the next milestones. They are not implemented yet.

## Two options for semantic extraction

| | API-key option | Local option |
| --- | --- | --- |
| Speech | Hosted transcription API | faster-whisper small, CPU INT8 |
| Scene and action metadata | Hosted vision-language API | Qwen2-VL-2B-Instruct |
| Execution | Network and provider account required | Download weights once, then run offline |
| Trade-off | Usage charges and media sent to provider | Local setup, memory and inference time |
| Suggested role | Optional comparison with consent | Primary reproducible demo path |

The API option is a proposed integration. Store keys in environment variables, never in the repository or `.smc` packages. Select a provider and check its data handling and cost before sending recordings. The local option uses [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and [Qwen2-VL-2B-Instruct](https://huggingface.co/Qwen/Qwen2-VL-2B-Instruct). On the RTX 3050 6 GB, run passes sequentially and measure Qwen's memory before enabling it by default.

Both options should emit the same timestamped event schema. Treat generated descriptions as approximate and preserve actual slide pixels and cut boundaries.

## Visual pipeline

Input video → Normalize → Extract slides and speaker anchors → Add timed semantic events (planned) → Package → Reconstruct

Open [ui/index.html](ui/index.html) directly in a browser. Load benchmark and motion JSON reports to inspect results. The dashboard illustrates the pipeline and does not execute Python.

## Run the existing codec

```powershell
python -m pip install -r requirements.txt
python -m smc encode lecture.mp4 -o lecture.smc --roi 960,504,288,162
python -m smc decode lecture.smc -o reconstructed.mp4
python -m smc encode lecture.mp4 -o slides.smc --roi 960,504,288,162 --detect-slides
python -m smc benchmark lecture.mp4 slides.smc -o outputs/benchmark
```

Install FFmpeg and FFprobe on PATH or pass `--ffmpeg` and `--ffprobe`. The ROI is measured after normalization to 1280×720. The slide fill assumes a blank uniform region behind the webcam. Run `python -m pytest -q` with pytest and FFmpeg installed.

Optional RIFE requires a local NCNN Vulkan executable and compatible v4 model. See [motion evaluation](docs/motion-evaluation.md).

## Next steps

1. Add timestamped ASR and a shared event schema with start/end, dialogue, reference frame, importance and reconstruction policy.
2. Select anchors around slide changes and measured speaker motion. Compare fixed, cut-only and adaptive sampling at similar byte budgets.
3. Add gated local VLM metadata and an optional API adapter behind the same interface.
4. Evaluate term retention, slide readability, event preservation, boundary jumps, A/V sync, latency and memory on held-out clips.
5. Simplify the visual demo around source versus reconstruction, event timeline and size/compute comparisons. Keep advanced logs optional.

## Evidence and references

- [Problem statements](concept-files/SIC_Hackathon_GenAI_Problem_Statements.pdf), Problem 3
- [Architecture proposal](concept-files/Hybrid_Codec_Architecture.pdf)
- [Encoder design](docs/encoder-design.md)
- [Real recording evaluation](docs/real-lecture-evaluation.md)

The supplied talking-head stress test lacks slides. A slide-and-webcam benchmark is still needed. Hold remains the default because RIFE distorted captions and took substantially longer on that clip.
