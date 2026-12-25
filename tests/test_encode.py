import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from smc.encode import anchor_frames, encode
from smc.manifest import validate_manifest


FFMPEG = os.environ.get("SMC_FFMPEG") or shutil.which("ffmpeg")
FFPROBE = os.environ.get("SMC_FFPROBE") or shutil.which("ffprobe")


class AnchorTests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(anchor_frames(1), [0])
        self.assertEqual(anchor_frames(31), [0, 30])
        self.assertEqual(anchor_frames(300), [*range(0, 300, 30), 299])
        with self.assertRaises(ValueError):
            anchor_frames(0)

    def test_roi_bounds(self):
        with self.assertRaisesRegex(ValueError, "fit"):
            encode("unused.mp4", "unused.smc", (1270, 0, 20, 10))


@unittest.skipUnless(FFMPEG and FFPROBE, "FFmpeg and FFprobe are required")
class EncoderIntegrationTests(unittest.TestCase):
    def test_package_and_byte_report(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.mp4"
            output = root / "lecture.smc"
            subprocess.run([
                FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "color=white:size=640x360:rate=30:duration=1.1",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=1.1",
                "-vf", "drawbox=x=480:y=252:w=144:h=81:color=blue:t=fill",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-shortest", str(source),
            ], check=True)
            report = encode(source, output, (960, 504, 288, 162),
                            ffmpeg=FFMPEG, ffprobe=FFPROBE)
            with ZipFile(output) as package:
                manifest = json.loads(package.read("manifest.json"))
                sizes = {entry.filename: entry.file_size for entry in package.infolist()}
                validate_manifest(manifest, sizes)
                self.assertEqual([a["frame"] for a in manifest["anchors"]], [0, 30, 32])
                self.assertEqual(report["audio_bytes"], sizes["audio.m4a"])
                self.assertEqual(report["slide_bytes"], sizes["slide.webp"])
                self.assertEqual(report["anchor_bytes"], sum(
                    sizes[a["file"]] for a in manifest["anchors"]
                ))
                self.assertEqual(report["total_bytes"], output.stat().st_size)
                self.assertEqual(report["total_bytes"], sum(sizes.values()) +
                                 report["zip_overhead_bytes"])
