import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from smc.encode import encode
from smc.decode import decode
from smc.package import open_package
from smc.evaluate import evaluate

FFMPEG = os.environ.get("SMC_FFMPEG") or shutil.which("ffmpeg")
FFPROBE = os.environ.get("SMC_FFPROBE") or shutil.which("ffprobe")


@unittest.skipUnless(FFMPEG and FFPROBE, "FFmpeg and FFprobe are required")
class AdaptiveRoundTrip(unittest.TestCase):
    def test_adaptive_metadata_and_decode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, package, output = root / "source.mp4", root / "clip.smc", root / "out.mp4"
            subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
                            "-f", "lavfi", "-i", "color=white:size=640x360:rate=30:duration=0.8",
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=0.8",
                            "-vf", "drawbox=x=480:y=252:w=144:h=81:color=blue:t=fill",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                            "-shortest", str(source)], check=True)
            metadata = root / "metadata.json"
            metadata.write_text('{"dialogue":[{"w":"Hello","s":0,"e":0.4}]}', encoding="utf-8")
            report = encode(source, package, (960, 504, 288, 162), profile="balanced",
                            metadata_path=metadata, ffmpeg=FFMPEG, ffprobe=FFPROBE)
            with open_package(package) as opened:
                self.assertEqual(opened.manifest["anchor_method"], "mean-absolute-rgb")
                self.assertEqual(opened.manifest["metadata"]["dialogue"][0]["w"], "Hello")
                self.assertEqual(opened.manifest["anchors"][-1]["frame"], 23)
            result = decode(package, output, ffmpeg=FFMPEG, ffprobe=FFPROBE)
            self.assertEqual(result["frame_count"], 24)
            self.assertEqual(report["total_bytes"], package.stat().st_size)
            metrics = evaluate(source, output, (960, 504, 288, 162), ffmpeg=FFMPEG)
            self.assertEqual(metrics["frames"], 24)
            self.assertGreaterEqual(metrics["slide_mae_0_255"], 0)
            self.assertGreaterEqual(metrics["speaker_temporal_change_error_0_255"], 0)
