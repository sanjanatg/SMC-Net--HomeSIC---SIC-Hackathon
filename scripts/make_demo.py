"""Generate a reproducible synthetic lecture and codec round trip."""
import argparse
import json
import math
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont
from smc.encode import encode
from smc.decode import decode


def font(size):
    for name in ("Arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def frame(index):
    im = Image.new("RGB", (640, 360), "#f5f7fb")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 640, 52), fill="#142b49")
    d.text((22, 13), "SMC-Net | Lecture demo", font=font(21), fill="white")
    second = index >= 60
    d.text((24, 72), "2. Reconstruction" if second else "1. Encoding",
           font=font(27), fill="#142b49")
    labels = ("Slide layer", "Speaker anchors", "Aligned audio") if second else (
        "Static slides", "Speaker crop", "Timed metadata")
    for i, label in enumerate(labels):
        x = 24 + i * 139
        d.rounded_rectangle((x, 133, x + 123, 181), radius=8, fill="#dbe8f7")
        d.text((x + 6, 148), label, font=font(12), fill="#142b49")
    d.text((24, 216), "Synthetic visual example", font=font(16), fill="#465c76")
    # The speaker occupies the fixed ROI (480,252)-(624,333).
    d.rectangle((480, 252, 623, 332), fill="#31577a")
    shift = int(7 * math.sin(index / 7))
    d.ellipse((522 + shift, 256, 556 + shift, 290), fill="#f3c39a")
    d.ellipse((501 + shift, 289, 579 + shift, 350), fill="#78b5ae")
    # Clip the torso to the ROI.
    d.rectangle((480, 333, 639, 359), fill="#f5f7fb")
    d.rectangle((625, 252, 639, 332), fill="#f5f7fb")
    return im


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="outputs/demo")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--audio-kbps", type=int, default=24)
    args = parser.parse_args()
    root = Path(args.output)
    root.mkdir(parents=True, exist_ok=True)
    source = root / "synthetic.mp4"
    command = [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
               "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "640x360",
               "-framerate", "30", "-i", "pipe:0", "-f", "lavfi", "-i",
               "sine=frequency=440:sample_rate=48000:duration=4",
               "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
               str(source)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    try:
        for i in range(120):
            process.stdin.write(frame(i).tobytes())
    finally:
        process.stdin.close()
    if process.wait():
        raise RuntimeError("FFmpeg failed to generate demo")
    metadata = root / "metadata.json"
    metadata.write_text(json.dumps({"summary": [
        {"t_start": 0, "t_end": 2, "topic": "Encoding"},
        {"t_start": 2, "t_end": 4, "topic": "Reconstruction"}]}, indent=2), encoding="utf-8")
    package = root / "demo.smc"
    report = encode(source, package, (960, 504, 288, 162), slide_frames=[0, 60],
                    profile="balanced", metadata_path=metadata, audio_kbps=args.audio_kbps, slide_quality=90,
                    ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
    result = decode(package, root / "reconstructed.mp4", ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
    (root / "roundtrip.json").write_text(json.dumps({"encode": report, "decode": result}, indent=2),
                                         encoding="utf-8")
    print(json.dumps({"encode": report, "decode": result}, indent=2))


if __name__ == "__main__":
    main()
