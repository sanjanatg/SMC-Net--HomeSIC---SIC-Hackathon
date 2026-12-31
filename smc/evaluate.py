"""Lightweight aligned image metrics for reviewing lecture reconstructions."""
from contextlib import ExitStack
import math
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageStat
from .media import MediaError


def _read_frame(stream, size):
    chunks = bytearray()
    while len(chunks) < size:
        chunk = stream.read(size - len(chunks))
        if not chunk:
            break
        chunks.extend(chunk)
    if chunks and len(chunks) != size:
        raise MediaError("Incomplete evaluation frame")
    return bytes(chunks)


def _metrics(diff, mask):
    stats = ImageStat.Stat(diff, mask)
    return sum(stats.mean) / 3, sum(v * v for v in stats.rms) / 3


def evaluate(source, reconstruction, box, *, ffmpeg="ffmpeg"):
    """Compare aligned 30 fps video at 320x180 using pixel-based proxies.

    The temporal metric compares magnitudes of consecutive speaker changes.
    These measurements do not estimate semantic accuracy or lip synchronization.
    """
    x, y, w, h = box
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > 1280 or y + h > 720:
        raise ValueError("ROI must fit the normalized frame")
    width, height = 320, 180
    speaker = Image.new("L", (width, height))
    from PIL import ImageDraw
    ImageDraw.Draw(speaker).rectangle(
        (math.floor(x / 4), math.floor(y / 4),
         math.ceil((x + w) / 4) - 1, math.ceil((y + h) / 4) - 1), fill=255)
    slide = ImageChops.invert(speaker)
    if not slide.getbbox():
        raise ValueError("ROI must leave some slide area")
    normalize = ("setpts=PTS-STARTPTS,fps=30:start_time=0,"
                 "scale=w='trunc(min(1280,720*dar)/2)*2':"
                 "h='trunc(min(720,1280/dar)/2)*2',setsar=1,"
                 "pad=1280:720:(ow-iw)/2:(oh-ih)/2,scale=320:180")
    def command(path, vf):
        return [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(path),
                "-map", "0:v:0", "-vf", vf, "-fps_mode", "passthrough",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    count = 0
    slide_mae = slide_mse = speaker_mae = temporal_mae = 0.0
    previous = None
    with ExitStack() as stack:
        processes = []
        logs = []
        try:
            for path, vf in ((source, normalize), (reconstruction, "scale=320:180")):
                log = stack.enter_context(tempfile.TemporaryFile())
                logs.append(log)
                try:
                    processes.append(subprocess.Popen(command(path, vf), stdout=subprocess.PIPE,
                                                      stderr=log))
                except FileNotFoundError as exc:
                    raise MediaError(f"Executable not found: {ffmpeg}") from exc
            while True:
                raw = [_read_frame(p.stdout, width * height * 3) for p in processes]
                if not any(raw):
                    break
                if not all(raw):
                    raise ValueError("Source and reconstruction have different frame counts")
                images = [Image.frombytes("RGB", (width, height), data) for data in raw]
                diff = ImageChops.difference(*images)
                mae, mse = _metrics(diff, slide)
                slide_mae += mae
                slide_mse += mse
                speaker_mae += _metrics(diff, speaker)[0]
                if previous is not None:
                    changes = [ImageChops.difference(a, b) for a, b in zip(images, previous)]
                    temporal_mae += _metrics(ImageChops.difference(*changes), speaker)[0]
                previous = images
                count += 1
            for p, log in zip(processes, logs):
                if p.wait():
                    log.seek(0)
                    raise MediaError(log.read().decode(errors="replace"))
        finally:
            for p in processes:
                if p.poll() is None:
                    p.kill()
                p.wait()
                if p.stdout:
                    p.stdout.close()
    if not count:
        raise ValueError("No frames to evaluate")
    mse = slide_mse / count
    return {"frames": count, "resolution": [width, height],
            "slide_mae_0_255": slide_mae / count,
            "slide_psnr_db": 10 * math.log10(255 ** 2 / mse) if mse else None,
            "speaker_mae_0_255": speaker_mae / count,
            "speaker_temporal_change_error_0_255": temporal_mae / (count - 1) if count > 1 else None}
