# SMC-Net · Team HomeSic

An experimental semantic media codec for the Samsung Innovation Campus GenAI Hackathon, Problem 3. The goal is to preserve a lecture's meaning and continuity using selected visual references and timing information.

## Current implementation

- Local FFmpeg normalization, fixed speaker crops, slide detection and v1 ZIP/JSON or experimental v2 MessagePack/Zstandard packaging.
- Hold reconstruction and optional local RIFE interpolation.
- H.264/H.265 benchmarks, byte accounting and motion comparisons.
- [Visual inspector](ui/index.html) and [recording checklist](docs/slide-webcam-checklist.md).

The current package primarily stores images and AAC. Timestamped dialogue, semantic events and event-aware selection are the next milestones. They are not implemented yet.

### What has been built

| Component | Implementation |
| --- | --- |
| Media preparation | `smc/media.py` probes streams, normalizes to 720p/30 fps with padding, aligns AAC and optionally exports 16 kHz mono WAV. |
| Encoder | `smc/encode.py` saves slide plates and fixed speaker anchors, supports manual or detected slide boundaries, and reports byte counts. |
| Container | `smc/manifest.py` validates timing, ROI and asset sizes. `smc/package.py` reads v1 ZIP/JSON and v2 MessagePack/Zstandard. |
| Decoder | `smc/decode.py` composites held crops and muxes audio. Optional `smc/rife.py` runs local RIFE NCNN Vulkan interpolation. |
| Evaluation | `smc/benchmark.py` compares H.264/H.265 using matched AAC. `smc/motion_compare.py` reports hold/RIFE timing, sampled GPU memory and visual review sheets. |
| Demo | `ui/index.html` is a standalone dashboard with report loading, pipeline diagrams and a roadmap. |
| Evidence | Synthetic integration tests and a 47.37 s talking-head evaluation are documented in [real-lecture evaluation](docs/real-lecture-evaluation.md). |

The current implementation uses a fixed ROI and solid slide fill. Semantic extraction and adaptive event selection remain planned. The decoder currently targets trusted local packages.

## Environment setup

Use Python 3.10 or later. Create an isolated environment from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

On macOS/Linux use `python3 -m venv .venv` and `.venv/bin/python` in place of the Windows interpreter path. Using the environment's interpreter directly avoids PowerShell activation-policy changes. The `.venv/` directory is ignored by Git.

### Installed components

| Dependency | Purpose | Installation |
| --- | --- | --- |
| Pillow | Image loading and compositing | `requirements.txt` |
| msgpack | V2 manifest and binary payload | `requirements.txt` |
| zstandard | V2 compression | `requirements.txt` |
| pytest | Test runner | `requirements-dev.txt` |
| FFmpeg / FFprobe | Media conversion, probing and muxing | External executables |
| RIFE NCNN Vulkan v4.6 | Optional local interpolation | External runtime and model directory |

The project machine used Python 3.10, FFmpeg 6.0 and an RTX 3050 Laptop GPU with 6 GB VRAM. FFmpeg and the optional RIFE runtime were downloaded into the ignored `.cache/` directory. They are not included in the repository or installed by pip. The baseline runs on CPU. Whisper and Qwen are planned integrations and are not required or installed by the project requirements.

Install [FFmpeg](https://ffmpeg.org/download.html) with libx264 support and ensure `ffmpeg` and `ffprobe` are on PATH, or pass their executable paths with `--ffmpeg` and `--ffprobe`. For RIFE setup and runtime provenance see [motion evaluation](docs/motion-evaluation.md).

To include media integration tests, set the executable paths in PowerShell if they are outside PATH.

```powershell
$env:SMC_FFMPEG = "C:\path\to\ffmpeg.exe"
$env:SMC_FFPROBE = "C:\path\to\ffprobe.exe"
# Optional GPU integration test
$env:SMC_RIFE_EXE = "C:\path\to\rife-ncnn-vulkan.exe"
$env:SMC_RIFE_MODEL = "C:\path\to\rife-v4.6"
.\.venv\Scripts\python.exe -m pytest -q
```

Tests requiring missing external tools are skipped. The RIFE integration test also requires a compatible Vulkan device.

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
