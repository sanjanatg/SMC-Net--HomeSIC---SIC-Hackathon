# SMC-Net Team HomeSic

A research prototype for Samsung Innovation Campus GenAI Problem 3. It separates a lecture into slide images, speaker crops, aligned audio and optional timed language metadata, then reconstructs a 720p MP4.

## Quick start

Install Python 3.10+ and FFmpeg with libx264, libx265 and libwebp support. Ensure `ffmpeg` and `ffprobe` are on PATH.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.make_demo
```

The demo creates `outputs/demo/synthetic.mp4`, `demo.smc`, `reconstructed.mp4` and `roundtrip.json`. It uses a synthetic avatar and a tone, so it demonstrates the pipeline without a private recording. The generated files are ignored by Git.

## Encode a lecture

```powershell
python -m smc encode lecture.mp4 -o outputs/lecture.smc --roi 960,504,288,162 --detect-slides --profile balanced --audio-kbps 24 --slide-quality 90
python -m smc inspect outputs/lecture.smc -o outputs/inspection.json
python -m smc decode outputs/lecture.smc -o outputs/reconstructed.mp4
python -m smc benchmark lecture.mp4 outputs/lecture.smc -o outputs/benchmark
python -m smc evaluate lecture.mp4 outputs/reconstructed.mp4 --roi 960,504,288,162
```

The ROI is `x,y,width,height` **after** normalization to 1280Ãƒâ€”720. It must contain the speaker and cover a blank, uniform part of the slide. The encoder replaces that region in the slide plate with `--slide-color ffffff` by default. Check the result for damaged text or visible fill. Use `--slide-frames 0,450,900` to supply exact slide boundaries instead of detection. Frame numbers are at 30 fps. Supply `--ffmpeg` and `--ffprobe` if the executables are outside PATH.

## Options

| Option | Behavior |
| --- | --- |
| `--profile high\|balanced\|low` | Selects anchors against the last reference using a visual difference gate. Maximum gaps are 15, 30 and 90 frames. Without a profile, the original fixed 30-frame schedule is used. |
| `--clip-model PATH` | Uses local CLIP embeddings with cosine thresholds 0.96, 0.92 and 0.86 for the three profiles. Requires `--profile`. |
| `--audio-kbps N` | AAC target, 16Ã¢â‚¬â€œ320 kbps. At 64 kbps or below, audio is mono at 24 kHz. Default is 128 kbps. |
| `--slide-quality N` | WebP quality 1Ã¢â‚¬â€œ99, or lossless at 100. Default is 100. Inspect small equations after lossy encoding. |
| `--metadata FILE` | Imports validated timed dialogue and slide summaries from JSON. |
| `--whisper-model PATH` | Runs faster-whisper on CPU using an existing local model directory and stores word timestamps. |
| `--qwen-model PATH` | Generates slide topic phrases using an existing local Qwen2-VL model. Labels may be inaccurate. |
| `--mode rife` | Decoder option for local RIFE interpolation. Also supply `--rife-exe` and `--rife-model`. |

Install optional inference dependencies with `python -m pip install -r requirements-models.txt`. Model weights and the RIFE runtime are not included. Model passes run sequentially and use local files only. CPU Qwen inference can require substantial RAM and time. Supply only trusted local packages and model directories.

```powershell
python -m smc encode lecture.mp4 -o outputs/lecture.smc --roi 960,504,288,162 --detect-slides --profile balanced --clip-model C:/models/clip --whisper-model C:/models/whisper --qwen-model C:/models/qwen
python -m smc decode outputs/lecture.smc -o outputs/rife.mp4 --mode rife --rife-exe C:/tools/rife-ncnn-vulkan.exe --rife-model C:/models/rife-v4.6
```

Example metadata, in seconds from the normalized video start

```json
{
  "dialogue": [{"w": "Notice", "s": 0.42, "e": 0.78}],
  "summary": [{"t_start": 0.0, "t_end": 14.2, "topic": "Gradient descent"}]
}
```

Imported dialogue and summaries can be used independently. Avoid supplying the same field through both an import and a model. All timestamps must be ordered and within the clip duration.

## Results and scope

### Suggested higher-capacity models

The current local baseline uses Whisper Small, CLIP ViT-B/32 and optional Qwen2-VL-2B. The following are **proposed upgrades**, with planning estimates rather than measured SMC-Net gains.

| Option | Model | Estimated resources | Expected benefit |
| --- | --- | --- | --- |
| Local vision | Qwen2.5-VL-7B or Qwen3-VL-8B | Roughly 20–24 GB GPU memory for unquantized inference, or 8–12 GB as a 4-bit planning target | Better candidate slide descriptions and text/diagram interpretation, subject to testing |
| Local speech | Whisper Large-v3 or Turbo | Roughly 6–10 GB GPU memory as a starting budget, or CPU INT8 with more time | Potentially better transcription of technical terms and accents |
| Local image matching | CLIP ViT-L/14 | Roughly 2–5 GB GPU memory for a small inference workload | May improve visual matching; recalibrate thresholds |
| API vision | GPT-5.4 image input | API key, network and per-token charges | Stronger candidate descriptions without local GPU setup |

For the 6 GB GPU, keep the tested baseline and run heavier options separately on a larger machine or through an opt-in API. The API adapter and larger model architectures require integration work. Current metadata does not control anchor selection.

See the [detailed model recommendations](docs/model-recommendations.md) for references, memory assumptions, API cost examples, evaluation targets and implementation steps.

See [Local model verification](docs/local-model-verification.md) for the measured Whisper, CLIP and Qwen CPU runs, limitations and reproduction steps.

See [Project guide](docs/project-guide.md) for the architecture, changes, measured demo results and limitations. Open [the visual inspector](ui/index.html) to explore the pipeline and load benchmark JSON. Historical experiments remain in [real-lecture evaluation](docs/real-lecture-evaluation.md) and [motion evaluation](docs/motion-evaluation.md).

The implementation preserves source audio and uses a fixed speaker ROI. It does not implement automatic YOLO detection, diffusion reconstruction, TTS or Wav2Lip. Slide detection uses thumbnail differences, and the default adaptive gate uses RGB differences. CLIP is optional. The architecture PDF's 185 KB target is an estimate and has not been demonstrated. Evaluate real lectures before making quality or compression claims.
