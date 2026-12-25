"""Fixed-anchor v1 encoder for local lecture recordings."""

import json
from pathlib import Path
import tempfile
from time import perf_counter
from zipfile import ZIP_STORED, ZipFile

from .manifest import validate_manifest
from .media import _run, normalize_media


def anchor_frames(frame_count: int) -> list[int]:
    if type(frame_count) is not int or frame_count < 1:
        raise ValueError("frame_count must be a positive integer")
    return sorted({*range(0, frame_count, 30), frame_count - 1})


def _check_box(box: tuple[int, int, int, int], width: int, height: int) -> None:
    if len(box) != 4 or any(type(n) is not int for n in box):
        raise ValueError("speaker box must contain four integers")
    x, y, w, h = box
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
        raise ValueError("speaker box must fit within the normalized frame")


def encode(source: str | Path, output: str | Path,
           speaker_box: tuple[int, int, int, int], *,
           slide_rgb: tuple[int, int, int] = (255, 255, 255),
           ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> dict:
    """Create a v1 ZIP package and return its byte and timing report.

    The ROI must cover a blank area of the slide. Its pixels are replaced by
    slide_rgb when constructing the slide plate.
    """
    _check_box(speaker_box, 1280, 720)
    if len(slide_rgb) != 3 or any(type(n) is not int or not 0 <= n <= 255
                                   for n in slide_rgb):
        raise ValueError("slide_rgb must contain three integers from 0 to 255")
    started = perf_counter()
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    x, y, w, h = speaker_box
    color = "0x" + "".join(f"{n:02x}" for n in slide_rgb)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        work = Path(temporary)
        media = normalize_media(source, work / "media", ffmpeg=ffmpeg, ffprobe=ffprobe)
        frames = anchor_frames(media.frame_count)
        ff = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
              "-i", str(media.video)]
        slide = work / "slide.webp"
        _run([*ff, "-vf", f"drawbox=x={x}:y={y}:w={w}:h={h}:color={color}:t=fill",
              "-frames:v", "1", "-c:v", "libwebp", "-lossless", "1", str(slide)])
        selection = "+".join(f"eq(n,{frame})" for frame in frames)
        _run([*ff, "-vf", f"select='{selection}',crop={w}:{h}:{x}:{y}",
              "-fps_mode", "passthrough", "-c:v", "libwebp", "-quality", "85",
              "-start_number", "0", str(work / "speaker_%06d.webp")])
        crops = [work / f"speaker_{i:06d}.webp" for i in range(len(frames))]
        assets = [slide, *crops, media.audio]
        sizes = {file.name: file.stat().st_size for file in assets}
        manifest = {
            "version": 1, "width": 1280, "height": 720, "fps": 30,
            "frame_count": media.frame_count, "slide": slide.name,
            "speaker_box": list(speaker_box),
            "anchors": [{"frame": frame, "file": crop.name}
                        for frame, crop in zip(frames, crops)],
            "audio": media.audio.name,
        }
        validate_manifest(manifest, sizes)
        manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")
        archive = work / "package.smc"
        with ZipFile(archive, "w", compression=ZIP_STORED) as package:
            package.writestr("manifest.json", manifest_bytes)
            for file in assets:
                package.write(file, file.name)
        total = archive.stat().st_size
        report = {
            "total_bytes": total,
            "source_bytes": Path(source).stat().st_size,
            "slide_bytes": sizes[slide.name],
            "anchor_bytes": sum(sizes[file.name] for file in crops),
            "audio_bytes": sizes[media.audio.name],
            "manifest_bytes": len(manifest_bytes),
            "zip_overhead_bytes": total - sum(sizes.values()) - len(manifest_bytes),
            "frame_count": media.frame_count,
            "anchor_count": len(frames),
            "audio_encoding": {"codec": "aac", "target_bitrate": "128k",
                               "sample_rate": 48000, "reencoded": True},
            "source_audio_codec": media.source_probe["audio"].get("codec_name"),
        }
        report["package_to_source_ratio"] = total / report["source_bytes"]
        archive.replace(output)
    report["encode_seconds"] = perf_counter() - started
    return report
