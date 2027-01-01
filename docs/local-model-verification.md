# Local model verification

This run used a 30.03-second excerpt of the supplied Creative Commons lecture recording. It is a full-screen talking head with captions, not a slide-and-webcam lecture. The manually selected ROI was `[250, 100, 1010, 610]`. The static plate therefore cannot represent changing captions inside or outside that ROI faithfully.

## Results

All packages used 1280×720 at 30 fps, 901 frames, one plate, WebP quality 90 and re-encoded 64 kbps target AAC. Times are single CPU runs on this machine and include normalization. Asset counts are uncompressed logical bytes.

| Method | Package bytes | Anchors | Anchor bytes | Audio bytes | Encode seconds | Decode seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed 30 | 1,157,147 | 31 | 891,638 | 254,452 | 16.61 | 5.81 |
| Local CLIP balanced | 1,157,190 | 31 | 891,638 | 254,452 | 128.91 | 6.04 |
| RGB balanced + Whisper | 1,187,860 | 32 | 922,276 | 254,452 | 29.31 | 6.12 |

Fixed and CLIP had identical measured speaker MAE (9.146/255) and temporal change error (1.300/255). RGB plus Whisper measured 9.423 and 1.269 respectively. These low-resolution pixel metrics do not establish semantic quality. Whisper produced 90 timed words spanning 0.00–29.96 s. Its transcript is included in the package size. The comparison does not isolate transcript overhead from anchor-selection changes.

Qwen2-VL-2B-Instruct generated the topic `Creative Commons` for one locally extracted frame in 23.58 seconds including model loading. This was a single-frame smoke test, not a full slide-summary benchmark. No API was used. The current selector uses RGB or CLIP image similarity; transcript and Qwen topics do not yet drive anchor selection.

## Reproduction

Install the optional models in a virtual environment using matching PyTorch and Torchvision builds. This run used Python 3.10, CPU PyTorch 2.14.1, Torchvision 0.29.2, Transformers 4.57.6 and faster-whisper 1.2.1. Obtain the public model weights separately and keep them outside Git.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install 'transformers>=4.45,<5' 'faster-whisper>=1.0,<2'
python -m smc encode excerpt.mp4 -o outputs/fixed.smc --roi 250,100,1010,610 --slide-frames 0 --audio-kbps 64 --slide-quality 90
python -m smc encode excerpt.mp4 -o outputs/clip.smc --roi 250,100,1010,610 --slide-frames 0 --profile balanced --clip-model C:/models/clip --audio-kbps 64 --slide-quality 90
python -m smc encode excerpt.mp4 -o outputs/whisper.smc --roi 250,100,1010,610 --slide-frames 0 --profile balanced --whisper-model C:/models/whisper --audio-kbps 64 --slide-quality 90
```

Use the environment's Python for all commands and ensure FFmpeg and FFprobe are on PATH. The next useful experiment is a real slide-and-webcam clip with annotated transitions and reference text, comparing fixed, cut-only and adaptive selection at matched byte budgets.
