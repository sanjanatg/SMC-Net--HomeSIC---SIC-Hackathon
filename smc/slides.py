"""Slide-boundary helpers for normalized lecture video."""

from contextlib import suppress
import math
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageStat

from .media import MediaError


def detect_slide_frames(video: Path, box: tuple[int, int, int, int], *,
                        ffmpeg: str = "ffmpeg", threshold: float = 12.0,
                        min_gap: int = 15) -> list[int]:
    """Find hard slide changes using consecutive thumbnails outside the ROI.

    This heuristic can miss small text edits and flag animations. Review its
    output against the source before using it for a benchmark.
    """
    if threshold <= 0 or min_gap < 1:
        raise ValueError("threshold and min_gap must be positive")
    width, height = 160, 90
    x, y, w, h = box
    mask = (math.floor(x * width / 1280), math.floor(y * height / 720),
            math.ceil((x + w) * width / 1280) - 1,
            math.ceil((y + h) * height / 720) - 1)
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(video),
               "-vf", f"scale={width}:{height}", "-fps_mode", "passthrough",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    with tempfile.TemporaryFile() as errors:
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors)
        except FileNotFoundError as exc:
            raise MediaError(f"Executable not found: {ffmpeg}") from exc
        boundaries = [0]
        previous = None
        index = 0
        try:
            assert process.stdout is not None
            while data := process.stdout.read(width * height * 3):
                if len(data) != width * height * 3:
                    raise MediaError("Incomplete thumbnail frame")
                image = Image.frombytes("RGB", (width, height), data)
                ImageDraw.Draw(image).rectangle(mask, fill=(0, 0, 0))
                if previous is not None and index - boundaries[-1] >= min_gap:
                    difference = ImageStat.Stat(ImageChops.difference(image, previous)).mean
                    if sum(difference) / 3 >= threshold:
                        boundaries.append(index)
                previous = image
                index += 1
            if process.wait():
                errors.seek(0)
                raise MediaError(errors.read().decode(errors="replace"))
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            if process.stdout:
                with suppress(OSError):
                    process.stdout.close()
    return boundaries
