"""Local v1 package reconstruction with hold-based speaker motion."""

from bisect import bisect_right
from contextlib import suppress
from io import BytesIO
import json
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter
from typing import Protocol
from zipfile import BadZipFile

from PIL import Image, ImageOps

from .manifest import ManifestError, validate_manifest
from .media import MediaError, _run, probe_media
from .package import open_package


class DecodeError(RuntimeError):
    """The package or reconstructed media could not be decoded."""


class FrameInterpolator(Protocol):
    """Optional future backend for estimating a crop between two anchors."""

    def interpolate(self, left: Image.Image, right: Image.Image,
                    position: float) -> Image.Image: ...


class CropTimeline:
    """Select a crop at a frame index, with optional interpolation."""

    def __init__(self, frames: list[int], crops: list[Image.Image],
                 interpolator: FrameInterpolator | None = None):
        self.frames = frames
        self.crops = crops
        self.interpolator = interpolator
        self._prepared_left = None

    def crop_at(self, frame: int) -> Image.Image:
        left = bisect_right(self.frames, frame) - 1
        if left < 0:
            raise ValueError("frame precedes the first anchor")
        if (self.interpolator is None or self.frames[left] == frame
                or left + 1 == len(self.frames)):
            return self.crops[left]
        if self._prepared_left != left:
            prepare = getattr(self.interpolator, "prepare", None)
            if prepare is not None:
                prepare(self.crops[left], self.crops[left + 1],
                        self.frames[left + 1] - self.frames[left])
            self._prepared_left = left
        position = ((frame - self.frames[left]) /
                    (self.frames[left + 1] - self.frames[left]))
        return self.interpolator.interpolate(self.crops[left], self.crops[left + 1],
                                             position)


def _image(data: bytes, name: str) -> Image.Image:
    try:
        with Image.open(BytesIO(data)) as image:
            image.load()
            return image.convert("RGB")
    except (OSError, ValueError) as exc:
        raise DecodeError(f"Cannot decode image {name}") from exc


def _fit_crop(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    if image.size == size:
        return image
    return ImageOps.pad(image, size, method=Image.Resampling.LANCZOS, color=(0, 0, 0))


def _write_video(slides: list[tuple[int, Image.Image]], timeline: CropTimeline, box: list[int],
                 count: int, fps: int, audio: Path, output: Path, ffmpeg: str) -> None:
    x, y, width, height = box
    slide = slides[0][1]
    slide_frames = [frame for frame, _ in slides]
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-f", "rawvideo", "-pixel_format", "rgb24",
        "-video_size", f"{slide.width}x{slide.height}", "-framerate", str(fps),
        "-i", "pipe:0", "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "copy",
        "-movflags", "+faststart", str(output),
    ]
    # Store FFmpeg diagnostics separately while streaming frames to its stdin.
    with tempfile.TemporaryFile() as diagnostics:
        try:
            process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                       stdout=subprocess.DEVNULL, stderr=diagnostics)
        except FileNotFoundError as exc:
            raise DecodeError(f"Executable not found: {ffmpeg}") from exc
        try:
            assert process.stdin is not None
            last_crop = None
            last_slide = None
            pixels = b""
            for index in range(count):
                crop = timeline.crop_at(index)
                slide = slides[bisect_right(slide_frames, index) - 1][1]
                if crop is not last_crop or slide is not last_slide:
                    canvas = slide.copy()
                    canvas.paste(_fit_crop(crop, (width, height)), (x, y))
                    pixels = canvas.tobytes()
                    last_crop = crop
                    last_slide = slide
                process.stdin.write(pixels)
            process.stdin.close()
            code = process.wait()
        except BaseException as exc:
            process.kill()
            process.wait()
            if isinstance(exc, BrokenPipeError):
                diagnostics.seek(0)
                raise DecodeError(diagnostics.read().decode(errors="replace")) from exc
            raise
        finally:
            if process.stdin is not None and not process.stdin.closed:
                with suppress(OSError):
                    process.stdin.close()
        if code:
            diagnostics.seek(0)
            raise DecodeError(diagnostics.read().decode(errors="replace"))


def decode(source: str | Path, output: str | Path, *, mode: str = "hold",
           interpolator: FrameInterpolator | None = None, ffmpeg: str = "ffmpeg",
           ffprobe: str = "ffprobe") -> dict:
    """Reconstruct an MP4 from a v1 or multi-slide v2 package."""
    if mode not in ("hold", "interpolate"):
        raise ValueError("mode must be hold or interpolate")
    if mode == "interpolate" and interpolator is None:
        raise ValueError("interpolate mode requires an interpolator")
    started = perf_counter()
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
            work = Path(temporary)
            with open_package(source) as package:
                manifest = package.manifest
                validate_manifest(manifest, package.sizes)
                slide_entries = (manifest["slides"] if manifest["version"] == 2 else
                                 [{"frame": 0, "file": manifest["slide"]}])
                slides = []
                for entry in slide_entries:
                    image = _image(package.read(entry["file"]), entry["file"])
                    if image.size != (manifest["width"], manifest["height"]):
                        raise DecodeError("Slide dimensions do not match the manifest")
                    slides.append((entry["frame"], image))
                slide = slides[0][1]
                frames = [anchor["frame"] for anchor in manifest["anchors"]]
                crops = [_image(package.read(anchor["file"]), anchor["file"])
                         for anchor in manifest["anchors"]]
                audio = work / "audio.m4a"
                audio.write_bytes(package.read(manifest["audio"]))
            timeline = CropTimeline(frames, crops, interpolator if mode == "interpolate" else None)
            movie = work / "decoded.mp4"
            _write_video(slides, timeline, manifest["speaker_box"], manifest["frame_count"],
                         manifest["fps"], audio, movie, ffmpeg)
            if not movie.exists() or movie.stat().st_size == 0:
                raise DecodeError("FFmpeg produced no video")
            probe = probe_media(movie, ffprobe)
            video = probe["video"]
            if (probe["frame_count"] != manifest["frame_count"]
                    or (video["width"], video["height"]) != slide.size
                    or video.get("avg_frame_rate") != "30/1"
                    or probe["audio"] is None):
                raise DecodeError("Reconstructed stream metadata does not match the manifest")
            expected_duration = manifest["frame_count"] / manifest["fps"]
            video_duration = video.get("duration")
            if video_duration is not None and abs(float(video_duration) - expected_duration) > 1 / manifest["fps"]:
                raise DecodeError("Reconstructed video duration does not match the manifest")
            # Decode the audio stream once to check that its packets are readable.
            _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-xerror", "-i", str(movie),
                  "-map", "0:a:0", "-f", "null", "-"])
            movie.replace(output)
    except (BadZipFile, KeyError, UnicodeError, json.JSONDecodeError,
            ManifestError, MediaError) as exc:
        raise DecodeError(str(exc)) from exc
    return {
        "decode_seconds": perf_counter() - started,
        "frame_count": probe["frame_count"], "width": video["width"],
        "height": video["height"], "fps": manifest["fps"],
        "duration_s": probe["frame_count"] / manifest["fps"],
        "audio_duration_s": probe["audio"].get("duration"),
        "video_codec": video.get("codec_name"),
        "audio_codec": probe["audio"].get("codec_name"),
        "output_bytes": output.stat().st_size,
    }
