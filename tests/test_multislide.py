import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from smc.decode import decode
from smc.encode import encode
from smc.manifest import ManifestError, validate_manifest
from smc.package import open_package


FFMPEG = os.environ.get("SMC_FFMPEG") or shutil.which("ffmpeg")
FFPROBE = os.environ.get("SMC_FFPROBE") or shutil.which("ffprobe")


class MultiSlideManifestTests(unittest.TestCase):
    def test_boundary_anchors_required(self):
        manifest = {
            "version": 2, "width": 16, "height": 16, "fps": 30, "frame_count": 5,
            "speaker_box": [0, 0, 4, 4], "audio": "audio",
            "slides": [{"frame": 0, "file": "s0"}, {"frame": 3, "file": "s1"}],
            "anchors": [{"frame": 0, "file": "a"}, {"frame": 4, "file": "a"}],
        }
        assets = dict.fromkeys(["audio", "s0", "s1", "a"], 10)
        with self.assertRaisesRegex(ManifestError, "both sides"):
            validate_manifest(manifest, assets)
        manifest["anchors"][1:1] = [{"frame": 2, "file": "a"}, {"frame": 3, "file": "a"}]
        validate_manifest(manifest, assets)
        manifest["shot_cuts"] = [1]
        with self.assertRaisesRegex(ManifestError, "shot cuts"):
            validate_manifest(manifest, assets)
        manifest["anchors"].insert(1, {"frame": 1, "file": "a"})
        validate_manifest(manifest, assets)


@unittest.skipUnless(FFMPEG and FFPROBE, "FFmpeg and FFprobe are required")
class MultiSlideIntegrationTests(unittest.TestCase):
    def test_detect_encode_decode_transition(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, package, movie = (root / name for name in ("source.mp4", "test.smc", "out.mp4"))
            subprocess.run([
                FFMPEG, "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "color=white:size=640x360:rate=30:duration=2",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                "-vf", "drawbox=color=black:t=fill:enable='gte(n,30)',"
                       "drawbox=x=480:y=252:w=144:h=81:color=blue:t=fill",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-shortest", str(source),
            ], check=True)
            report = encode(source, package, (960, 504, 288, 162), detect_slides=True,
                            shot_cuts=[15],
                            ffmpeg=FFMPEG, ffprobe=FFPROBE)
            self.assertEqual(report["format_version"], 2)
            with open_package(package) as archive:
                manifest = archive.manifest
            self.assertEqual([s["frame"] for s in manifest["slides"]], [0, 30])
            self.assertEqual(manifest["shot_cuts"], [15])
            self.assertTrue({14, 15} <= {a["frame"] for a in manifest["anchors"]})
            decode(package, movie, ffmpeg=FFMPEG, ffprobe=FFPROBE)
            pixels = subprocess.check_output([
                FFMPEG, "-loglevel", "error", "-i", str(movie), "-vf",
                "select='eq(n,29)+eq(n,30)',crop=16:16:0:0,scale=1:1",
                "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
            ])
            self.assertEqual(len(pixels), 6)
            self.assertGreater(min(pixels[:3]), 230)
            self.assertLess(max(pixels[3:]), 25)
