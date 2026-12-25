import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave

from smc.media import MediaError, normalize_media, probe_media


FFMPEG = os.environ.get("SMC_FFMPEG") or shutil.which("ffmpeg")
FFPROBE = os.environ.get("SMC_FFPROBE") or shutil.which("ffprobe")


@unittest.skipUnless(FFMPEG and FFPROBE, "FFmpeg and FFprobe are required")
class MediaIntegrationTests(unittest.TestCase):
    def test_normalize_padded_video_and_delayed_audio(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.mp4"
            subprocess.run([
                FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=640x480:rate=24:duration=1",
                "-itsoffset", "0.2", "-f", "lavfi", "-i",
                "sine=frequency=440:sample_rate=48000:duration=0.8",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source),
            ], check=True)
            result = normalize_media(source, root / "out", asr=True,
                                     ffmpeg=FFMPEG, ffprobe=FFPROBE)
            probe = probe_media(result.video, FFPROBE)
            video = probe["video"]
            self.assertEqual((video["width"], video["height"]), (1280, 720))
            self.assertEqual(video["sample_aspect_ratio"], "1:1")
            self.assertEqual(video["avg_frame_rate"], "30/1")
            self.assertEqual(probe["cadence"], "CFR")
            self.assertEqual(result.frame_count, 30)
            self.assertGreater(result.audio.stat().st_size, 0)
            self.assertEqual(result.source_probe["video"]["width"], 640)
            with wave.open(str(result.wav), "rb") as wav:
                self.assertEqual((wav.getnchannels(), wav.getframerate()), (1, 16000))
                samples = wav.readframes(wav.getnframes())
            values = struct.unpack(f"<{len(samples) // 2}h", samples)
            self.assertAlmostEqual(len(values) / 16000, 1, places=3)
            onset = next(i for i, value in enumerate(values) if abs(value) > 500)
            self.assertAlmostEqual(onset / 16000, 0.2, delta=0.05)
            # A 4:3 source is centered with black side bars in a 16:9 frame.
            pixel = subprocess.check_output([
                FFMPEG, "-loglevel", "error", "-i", str(result.video),
                "-vf", "crop=16:16:0:0,scale=1:1", "-frames:v", "1",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
            ])
            self.assertLess(max(pixel), 20)

    def test_missing_audio_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "silent.mp4"
            subprocess.run([
                FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                "color=size=160x90:rate=30:duration=0.2",
                "-c:v", "libx264", str(source),
            ], check=True)
            with self.assertRaisesRegex(MediaError, "no audio"):
                normalize_media(source, Path(temporary) / "out",
                                ffmpeg=FFMPEG, ffprobe=FFPROBE)
