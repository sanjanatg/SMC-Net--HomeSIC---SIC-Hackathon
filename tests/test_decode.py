import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from PIL import Image

from smc.decode import CropTimeline, DecodeError, decode
from smc.encode import encode
from smc.media import probe_media


FFMPEG = os.environ.get("SMC_FFMPEG") or shutil.which("ffmpeg")
FFPROBE = os.environ.get("SMC_FFPROBE") or shutil.which("ffprobe")


def image_bytes(size=(16, 16)):
    data = io.BytesIO()
    Image.new("RGB", size, "white").save(data, format="WEBP")
    return data.getvalue()


class DecoderTests(unittest.TestCase):
    def test_hold_boundaries(self):
        crops = [Image.new("RGB", (2, 2), color) for color in ("red", "green", "blue")]
        timeline = CropTimeline([0, 30, 60], crops)
        for frame, expected in [(0, 0), (29, 0), (30, 1), (59, 1), (60, 2)]:
            self.assertIs(timeline.crop_at(frame), crops[expected])

    def test_missing_and_corrupt_assets(self):
        manifest = {
            "version": 1, "width": 16, "height": 16, "fps": 30, "frame_count": 1,
            "slide": "slide.webp", "speaker_box": [0, 0, 8, 8],
            "anchors": [{"frame": 0, "file": "crop.webp"}], "audio": "audio.m4a",
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for crop in (None, b"not an image"):
                package = root / "bad.smc"
                with ZipFile(package, "w") as archive:
                    archive.writestr("manifest.json", json.dumps(manifest))
                    archive.writestr("slide.webp", image_bytes())
                    archive.writestr("audio.m4a", b"audio")
                    if crop is not None:
                        archive.writestr("crop.webp", crop)
                with self.assertRaises(DecodeError):
                    decode(package, root / "out.mp4")
                self.assertFalse((root / "out.mp4").exists())

    def test_interpolation_requires_backend(self):
        with self.assertRaisesRegex(ValueError, "requires"):
            decode("unused.smc", "unused.mp4", mode="interpolate")


@unittest.skipUnless(FFMPEG and FFPROBE, "FFmpeg and FFprobe are required")
class RoundTripTests(unittest.TestCase):
    def test_ten_second_cli_round_trip(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, package, output = (root / name for name in
                                       ("source.mp4", "lecture.smc", "output.mp4"))
            subprocess.run([
                FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "color=white:size=640x360:rate=30:duration=10",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=10",
                "-vf", "drawbox=x=480:y=252:w=144:h=81:color=blue:t=fill",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-shortest", str(source),
            ], check=True)
            encoded = encode(source, package, (960, 504, 288, 162),
                             ffmpeg=FFMPEG, ffprobe=FFPROBE)
            result = subprocess.run([
                sys.executable, "-m", "smc", "decode", str(package), "-o", str(output),
                "--ffmpeg", FFMPEG, "--ffprobe", FFPROBE,
            ], check=True, capture_output=True, text=True)
            report = json.loads(result.stdout)
            self.assertEqual(report["frame_count"], 300)
            self.assertEqual((report["width"], report["height"], report["fps"]),
                             (1280, 720, 30))
            self.assertEqual(report["audio_codec"], "aac")
            self.assertAlmostEqual(report["duration_s"], 10)
            self.assertEqual(probe_media(output, FFPROBE)["frame_count"], 300)
            self.assertGreater(output.stat().st_size, 0)
            self.assertEqual(encoded["total_bytes"], package.stat().st_size)
            self.assertEqual(encoded["total_bytes"], sum(encoded[key] for key in (
                "slide_bytes", "anchor_bytes", "audio_bytes", "manifest_bytes",
                "zip_overhead_bytes",
            )))
            self.assertEqual(encoded["source_bytes"], source.stat().st_size)
            self.assertEqual(encoded["package_to_source_ratio"],
                             package.stat().st_size / source.stat().st_size)
