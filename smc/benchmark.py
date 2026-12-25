"""Local codec comparison using identical packaged audio for each baseline."""

import json
from pathlib import Path
import tempfile
from time import perf_counter

from .decode import decode
from .manifest import validate_manifest
from .media import _run, normalize_media, probe_media
from .package import open_package


def benchmark(source: str | Path, package: str | Path, output_dir: str | Path, *,
              ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe",
              encode_report: str | Path | None = None) -> dict:
    """Compare an SMC package with CRF H.264/H.265 using its audio stream.

    The caller must supply the source used to encode the package. CRF settings
    are starting points and do not imply equal file sizes or equal quality.
    """
    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    package = Path(package).resolve()
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        work = Path(temporary)
        with open_package(package) as archive:
            manifest = archive.manifest
            sizes = archive.sizes
            validate_manifest(manifest, sizes)
            audio = work / "audio.m4a"
            audio.write_bytes(archive.read(manifest["audio"]))
        audio_info = json.loads(_run([
            ffprobe, "-v", "error", "-show_streams", "-of", "json", str(audio)
        ]))["streams"][0]
        media = normalize_media(source, work / "normalized", ffmpeg=ffmpeg, ffprobe=ffprobe)
        if media.frame_count != manifest["frame_count"]:
            raise ValueError("source and package frame counts differ")
        slides = (manifest["slides"] if manifest["version"] == 2 else
                  [{"file": manifest["slide"]}])
        report = {
            "frame_count": media.frame_count, "fps": manifest["fps"],
            "duration_s": media.frame_count / manifest["fps"],
            "audio_bytes": audio.stat().st_size,
            "audio_codec": audio_info.get("codec_name"),
            "audio_bit_rate": audio_info.get("bit_rate"),
            "audio_sample_rate": audio_info.get("sample_rate"),
            "audio_policy": "same packaged AAC copied into both MP4 baselines",
            "ffmpeg_version": _run([ffmpeg, "-version"]).decode(errors="replace").splitlines()[0],
            "smc": {"bytes": package.stat().st_size,
                    "slide_bytes": sum(sizes[s["file"]] for s in slides),
                    "anchor_bytes": sum(sizes[a["file"]] for a in manifest["anchors"]),
                    "decode": decode(package, work / "reconstructed.mp4",
                                     ffmpeg=ffmpeg, ffprobe=ffprobe)},
            "baselines": {},
        }
        if encode_report is not None:
            report["smc"]["encode_report"] = json.loads(Path(encode_report).read_text(encoding="utf-8"))
        for name, codec, crf in (("h264", "libx264", "23"), ("h265", "libx265", "28")):
            movie = work / f"{name}.mp4"
            started = perf_counter()
            extra = ["-x265-params", "pools=2:frame-threads=2"] if name == "h265" else []
            command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                  "-i", str(media.video), "-i", str(audio), "-map", "0:v:0",
                  "-map", "1:a:0", "-c:v", codec, "-crf", crf, "-preset", "medium",
                  "-g", "250", "-pix_fmt", "yuv420p", *extra, "-c:a", "copy",
                  "-movflags", "+faststart", str(movie)]
            _run(command)
            elapsed = perf_counter() - started
            probe = probe_media(movie, ffprobe)
            if probe["frame_count"] != media.frame_count or probe["audio"] is None:
                raise ValueError(f"{name} baseline stream mismatch")
            report["baselines"][name] = {
                "bytes": movie.stat().st_size, "crf": int(crf),
                "encode_seconds": elapsed, "video_codec": probe["video"]["codec_name"],
                "audio_codec": probe["audio"]["codec_name"],
                "audio_bit_rate": probe["audio"].get("bit_rate"),
                "ffmpeg_arguments": command[1:],
            }
            movie.replace(output / movie.name)
    (output / "benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
