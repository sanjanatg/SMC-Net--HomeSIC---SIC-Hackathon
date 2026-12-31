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
           slide_frames: list[int] | None = None, detect_slides: bool = False,
           shot_cuts: list[int] | None = None,
           profile: str | None = None, metadata_path: str | Path | None = None,
           whisper_model: str | Path | None = None, clip_model: str | Path | None = None,
           qwen_model: str | Path | None = None, audio_kbps: int = 128,
           slide_quality: int = 100,
           ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> dict:
    """Create a v1 ZIP or multi-slide v2 package and return a byte report.

    The ROI must cover a blank area of the slide. Its pixels are replaced by
    slide_rgb when constructing the slide plate.
    """
    if type(slide_quality) is not int or not 1 <= slide_quality <= 100:
        raise ValueError("slide_quality must be an integer from 1 to 100")
    if clip_model is not None and profile is None:
        raise ValueError("CLIP requires an adaptive profile")
    _check_box(speaker_box, 1280, 720)
    if slide_frames is not None and detect_slides:
        raise ValueError("choose manual slide frames or detection")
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
        media = normalize_media(source, work / "media", asr=whisper_model is not None, audio_kbps=audio_kbps,
                                ffmpeg=ffmpeg, ffprobe=ffprobe)
        frames = anchor_frames(media.frame_count)
        if detect_slides:
            from .slides import detect_slide_frames
            slide_frames = detect_slide_frames(media.video, speaker_box, ffmpeg=ffmpeg)
        multislide = slide_frames is not None or shot_cuts is not None
        if slide_frames is None and multislide:
            slide_frames = [0]
        boundaries = slide_frames if multislide else [0]
        if (not boundaries or any(type(n) is not int for n in boundaries)
                or boundaries[0] != 0 or boundaries != sorted(set(boundaries))
                or boundaries[-1] >= media.frame_count):
            raise ValueError("slide frames must be sorted, unique, start at 0 and fit the video")
        if profile is not None:
            from .adaptive import select_anchors
            frames = select_anchors(media.video, speaker_box, media.frame_count, profile,
                                    boundaries=[*boundaries[1:], *(shot_cuts or [])], ffmpeg=ffmpeg,
                                    clip_model=clip_model)
        for frame in boundaries[1:]:
            frames = sorted({*frames, frame - 1, frame})
        if shot_cuts is not None:
            if (any(type(n) is not int or not 0 < n < media.frame_count for n in shot_cuts)
                    or shot_cuts != sorted(set(shot_cuts))):
                raise ValueError("shot cuts must be sorted, unique and inside the video")
            for frame in shot_cuts:
                frames = sorted({*frames, frame - 1, frame})
        ff = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
              "-i", str(media.video)]
        slides = []
        slide_codec = (["-lossless", "1"] if slide_quality == 100 else
                       ["-lossless", "0", "-quality", str(slide_quality)])
        for i, frame in enumerate(boundaries):
            slide = work / (f"slide_{i:03d}.webp" if multislide else "slide.webp")
            _run([*ff, "-vf", f"select='eq(n,{frame})',"
                  f"drawbox=x={x}:y={y}:w={w}:h={h}:color={color}:t=fill",
                  "-frames:v", "1", "-c:v", "libwebp", *slide_codec, str(slide)])
            slides.append(slide)
        selection = "+".join(f"eq(n,{frame})" for frame in frames)
        filter_file = work / "speaker-filter.txt"
        filter_file.write_text(f"select='{selection}',crop={w}:{h}:{x}:{y}", encoding="utf-8")
        _run([*ff, "-filter_script:v", str(filter_file),
              "-fps_mode", "passthrough", "-c:v", "libwebp", "-quality", "85",
              "-start_number", "0", str(work / "speaker_%06d.webp")])
        crops = [work / f"speaker_{i:06d}.webp" for i in range(len(frames))]
        assets = [*slides, *crops, media.audio]
        sizes = {file.name: file.stat().st_size for file in assets}
        manifest = {
            "version": 2 if multislide else 1, "width": 1280, "height": 720, "fps": 30,
            "frame_count": media.frame_count,
            "speaker_box": list(speaker_box),
            "anchors": [{"frame": frame, "file": crop.name}
                        for frame, crop in zip(frames, crops)],
            "audio": media.audio.name,
        }
        if multislide:
            manifest["slides"] = [{"frame": frame, "file": slide.name}
                                  for frame, slide in zip(boundaries, slides)]
            if shot_cuts is not None:
                manifest["shot_cuts"] = shot_cuts
        else:
            manifest["slide"] = slides[0].name
        if profile is not None:
            manifest["profile"] = profile
            manifest["anchor_method"] = "clip-cosine" if clip_model else "mean-absolute-rgb"
        if metadata_path is not None or whisper_model is not None or qwen_model is not None:
            from .semantic import load_metadata, transcribe_local, validate_metadata
            duration = media.frame_count / 30
            metadata = load_metadata(metadata_path, duration) if metadata_path else {}
            if whisper_model is not None:
                if "dialogue" in metadata:
                    raise ValueError("choose imported dialogue or local transcription")
                metadata.update(transcribe_local(media.wav, whisper_model, duration))
            if qwen_model is not None:
                if "summary" in metadata:
                    raise ValueError("choose imported summaries or local Qwen summaries")
                from .semantic import summarize_local
                metadata.update(summarize_local(list(zip(boundaries, slides)), media.frame_count, 30, qwen_model))
            validate_metadata(metadata, duration)
            manifest["metadata"] = metadata
        validate_manifest(manifest, sizes)
        archive = work / "package.smc"
        if multislide:
            from .package import write_v2
            manifest_size = write_v2(archive, manifest, assets)
        else:
            manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")
            manifest_size = len(manifest_bytes)
            with ZipFile(archive, "w", compression=ZIP_STORED) as package:
                package.writestr("manifest.json", manifest_bytes)
                for file in assets:
                    package.write(file, file.name)
        total = archive.stat().st_size
        report = {
            "total_bytes": total,
            "source_bytes": Path(source).stat().st_size,
            "slide_bytes": sum(sizes[slide.name] for slide in slides),
            "slide_count": len(slides),
            "slide_quality": slide_quality,
            "format_version": manifest["version"],
            "anchor_bytes": sum(sizes[file.name] for file in crops),
            "audio_bytes": sizes[media.audio.name],
            "manifest_bytes": manifest_size,
            "frame_count": media.frame_count,
            "anchor_count": len(frames),
            "audio_encoding": {"codec": "aac", "target_bitrate": f"{audio_kbps}k",
                               "sample_rate": 24000 if audio_kbps <= 64 else 48000, "reencoded": True},
            "source_audio_codec": media.source_probe["audio"].get("codec_name"),
        }
        if multislide:
            report["container_size_delta_bytes"] = total - sum(sizes.values()) - manifest_size
            report["asset_bytes_are_uncompressed"] = True
        else:
            report["zip_overhead_bytes"] = total - sum(sizes.values()) - manifest_size
        report["package_to_source_ratio"] = total / report["source_bytes"]
        archive.replace(output)
    report["encode_seconds"] = perf_counter() - started
    return report
