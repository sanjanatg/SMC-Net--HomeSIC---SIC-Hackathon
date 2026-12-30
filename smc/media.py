"""Deterministic FFmpeg media preparation for the v1 encoder."""

from dataclasses import dataclass
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import tempfile


class MediaError(RuntimeError):
    """Media probing or normalization failed."""


@dataclass(frozen=True)
class NormalizedMedia:
    video: Path
    audio: Path
    wav: Path | None
    frame_count: int
    source_probe: dict


def _run(args: list[str]) -> bytes:
    try:
        result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                check=True)
    except FileNotFoundError as exc:
        raise MediaError(f"Executable not found: {args[0]}") from exc
    except subprocess.CalledProcessError as exc:
        raise MediaError(exc.stderr.decode(errors="replace").strip()) from exc
    return result.stdout


def _probe_json(path: Path, ffprobe: str, options: list[str]) -> dict:
    data = _run([ffprobe, "-v", "error", *options, "-of", "json", str(path)])
    try:
        return json.loads(data)
    except (ValueError, TypeError) as exc:
        raise MediaError("FFprobe returned invalid JSON") from exc


def probe_media(path: str | Path, ffprobe: str = "ffprobe") -> dict:
    """Probe streams and classify cadence from decoded video timestamps.

    CFR classification allows one stream time-base tick of timestamp rounding.
    A stream with fewer than three usable timestamps is marked unknown.
    """
    path = Path(path)
    info = _probe_json(path, ffprobe, ["-show_streams", "-show_format"])
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise MediaError("Input has no video stream")
    frames = _probe_json(path, ffprobe, [
        "-select_streams", "v:0", "-show_frames",
        "-show_entries", "frame=best_effort_timestamp",
    ]).get("frames", [])
    timestamps = [int(f["best_effort_timestamp"]) for f in frames
                  if "best_effort_timestamp" in f]
    cadence = "unknown"
    if len(timestamps) == len(frames) and len(timestamps) >= 3:
        step = Fraction(timestamps[-1] - timestamps[0], len(timestamps) - 1)
        if step > 0 and all(
            abs(Fraction(t - timestamps[0]) - i * step) <= 1
            for i, t in enumerate(timestamps)
        ):
            cadence = "CFR"
        else:
            cadence = "VFR"
    start = video.get("start_time", "0")
    if timestamps:
        start = str(Fraction(timestamps[0]) * Fraction(video["time_base"]))
    return {"video": video, "audio": audio, "format": info.get("format", {}),
            "frame_count": len(frames), "cadence": cadence, "video_start": start}


def normalize_media(source: str | Path, output_dir: str | Path, *,
                    asr: bool = False, audio_kbps: int = 128, ffmpeg: str = "ffmpeg",
                    ffprobe: str = "ffprobe") -> NormalizedMedia:
    """Produce video-only CFR MP4 and aligned AAC, with optional ASR WAV.

    Audio is re-encoded to permit sample alignment and padding. Output duration
    follows the normalized video's decoded frame count.
    """
    if type(audio_kbps) is not int or not 16 <= audio_kbps <= 320:
        raise ValueError("audio_kbps must be an integer from 16 to 320")
    source = Path(source).resolve()
    info = probe_media(source, ffprobe)
    if info["audio"] is None:
        raise MediaError("Input has no audio stream")
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    base = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-copyts", "-i", str(source)]
    with tempfile.TemporaryDirectory(dir=output_dir) as temporary:
        work = Path(temporary)
        video = work / "normalized.mp4"
        vf = ("setpts=PTS-STARTPTS,fps=30:start_time=0,"
              "scale=w='trunc(min(1280,720*dar)/2)*2':"
              "h='trunc(min(720,1280/dar)/2)*2',setsar=1,"
              "pad=1280:720:(ow-iw)/2:(oh-ih)/2")
        _run([*base, "-map", "0:v:0", "-an", "-vf", vf, "-c:v", "libx264",
              "-pix_fmt", "yuv420p", "-fps_mode", "cfr", str(video)])
        normalized = probe_media(video, ffprobe)
        count = normalized["frame_count"]
        if count < 1:
            raise MediaError("Normalized video has no frames")
        duration = f"{count / 30:.9f}"
        start = Fraction(info["video_start"])
        offset = f"({start.numerator}/{start.denominator})"

        def audio_filter(rate: int) -> str:
            return (f"aresample={rate},asetpts=PTS-{offset}/TB,"
                    f"aresample={rate}:async=1:first_pts=0,apad,"
                    f"atrim=end={duration},asetpts=PTS-STARTPTS")

        audio = work / "audio.m4a"
        rate = 24000 if audio_kbps <= 64 else 48000
        channels = ["-ac", "1"] if audio_kbps <= 64 else []
        _run([*base, "-map", "0:a:0", "-vn", "-af", audio_filter(rate),
              "-c:a", "aac", "-b:a", f"{audio_kbps}k", *channels, str(audio)])
        wav = work / "audio.wav"
        if asr:
            _run([*base, "-map", "0:a:0", "-vn", "-af", audio_filter(16000),
                  "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)])
        for file in [video, audio, *([wav] if asr else [])]:
            file.replace(output_dir / file.name)
    return NormalizedMedia(output_dir / video.name, output_dir / audio.name,
                           output_dir / wav.name if asr else None, count, info)
