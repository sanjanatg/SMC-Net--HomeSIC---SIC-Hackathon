import math
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from smc.adaptive import visual_drift, select_anchors, PROFILES
from smc.semantic import transcribe_local, validate_metadata
from smc.manifest import validate_manifest, ManifestError


class SemanticTests(unittest.TestCase):
    def test_whisper_timestamps_are_python_floats(self):
        class ModelScalar(float):
            pass

        word = SimpleNamespace(word="Hello", start=ModelScalar(0.2), end=ModelScalar(0.8))
        model = SimpleNamespace(transcribe=lambda *args, **kwargs: ([SimpleNamespace(words=[word])], None))
        module = SimpleNamespace(WhisperModel=lambda *args, **kwargs: model)
        with patch.dict("sys.modules", {"faster_whisper": module}), patch("pathlib.Path.is_dir", return_value=True):
            result = transcribe_local("audio.wav", "model", 1)
        self.assertIs(type(result["dialogue"][0]["s"]), float)
        self.assertIs(type(result["dialogue"][0]["e"]), float)

    def test_valid_and_invalid_timing(self):
        validate_metadata({"dialogue": [{"w": "Hello", "s": 0, "e": 0.5}],
                           "summary": [{"topic": "Vectors", "t_start": 0, "t_end": 1}]}, 1)
        for end in [float("nan"), float("inf"), True, -1, 0, 2]:
            with self.subTest(end=end), self.assertRaises(ValueError):
                validate_metadata({"dialogue": [{"w": "Hello", "s": 0, "e": end}]}, 1)

    def test_order_and_text(self):
        for words in [[{"w": "", "s": 0, "e": 1}],
                      [{"w": "a", "s": 0.5, "e": 0.7}, {"w": "b", "s": 0, "e": 0.2}]]:
            with self.assertRaises(ValueError):
                validate_metadata({"dialogue": words}, 1)

    def test_manifest_rejects_bad_metadata(self):
        manifest = {"version": 1, "width": 2, "height": 2, "fps": 30,
                    "frame_count": 30, "speaker_box": [0, 0, 1, 1],
                    "slide": "s", "audio": "a", "anchors": [
                        {"frame": 0, "file": "c"}, {"frame": 29, "file": "c"}],
                    "metadata": {"dialogue": [{"w": "x", "s": 0, "e": 2}]}}
        with self.assertRaises(ManifestError):
            validate_manifest(manifest, {"s": 1, "a": 1, "c": 1})


class AdaptiveTests(unittest.TestCase):
    def test_drift_and_profiles(self):
        black = Image.new("RGB", (8, 8), "black")
        white = Image.new("RGB", (8, 8), "white")
        self.assertEqual(visual_drift(black, black), 0)
        self.assertEqual(visual_drift(black, white), 1)
        self.assertGreater(PROFILES["low"].max_gap, PROFILES["high"].max_gap)

    def test_invalid_selection(self):
        with self.assertRaises(ValueError):
            select_anchors("unused", (0, 0, 1, 1), 0)
        with self.assertRaises(ValueError):
            select_anchors("unused", (0, 0, 1, 1), 3, boundaries=[3])
