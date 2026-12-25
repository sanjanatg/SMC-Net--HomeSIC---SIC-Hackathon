import copy
import unittest

from smc.manifest import ManifestError, validate_manifest


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {
            "version": 1, "width": 1280, "height": 720, "fps": 30,
            "frame_count": 300, "slide": "slide.webp",
            "speaker_box": [960, 504, 288, 162],
            "anchors": [
                {"frame": 0, "file": "speaker_000.webp"},
                {"frame": 299, "file": "speaker_001.webp"},
            ],
            "audio": "audio.m4a",
        }
        self.assets = dict.fromkeys(
            ["slide.webp", "audio.m4a", "speaker_000.webp", "speaker_001.webp"], 100
        )

    def test_valid_manifest(self):
        validate_manifest(self.manifest, self.assets)

    def test_single_frame(self):
        self.manifest["frame_count"] = 1
        self.manifest["anchors"] = self.manifest["anchors"][:1]
        validate_manifest(self.manifest, self.assets)

    def test_optional_duration_and_fields(self):
        self.manifest["duration_s"] = 10.0
        self.manifest["future_metadata"] = {"topic": "calculus"}
        validate_manifest(self.manifest, self.assets)
        for duration in [9.99, float("nan"), float("inf"), True, "10"]:
            with self.subTest(duration=duration):
                self.manifest["duration_s"] = duration
                with self.assertRaises(ManifestError):
                    validate_manifest(self.manifest, self.assets)

    def test_invalid_dimensions_and_timing(self):
        for field, value in [
            ("version", 2), ("width", 0), ("height", True),
            ("fps", 24), ("frame_count", 0), ("frame_count", 300.0),
        ]:
            with self.subTest(field=field, value=value):
                manifest = copy.deepcopy(self.manifest)
                manifest[field] = value
                with self.assertRaises(ManifestError):
                    validate_manifest(manifest, self.assets)

    def test_invalid_boxes(self):
        for box in [[], [0, 0, 0, 1], [-1, 0, 1, 1], [1279, 0, 2, 1],
                    [0, 719, 1, 2], [False, 0, 1, 1]]:
            with self.subTest(box=box):
                self.manifest["speaker_box"] = box
                with self.assertRaises(ManifestError):
                    validate_manifest(self.manifest, self.assets)

    def test_invalid_anchors(self):
        for frames in [[], [1, 299], [0, 298], [0, 0, 299], [0, 299, 10],
                       [0, 300], [0, -1], [False, 299]]:
            with self.subTest(frames=frames):
                self.manifest["anchors"] = [
                    {"frame": frame, "file": "speaker_000.webp"} for frame in frames
                ]
                with self.assertRaises(ManifestError):
                    validate_manifest(self.manifest, self.assets)

    def test_missing_assets(self):
        for name in self.assets:
            with self.subTest(name=name):
                with self.assertRaises(ManifestError):
                    validate_manifest(self.manifest, {
                        key: size for key, size in self.assets.items() if key != name
                    })

    def test_empty_assets(self):
        for name in self.assets:
            with self.subTest(name=name):
                assets = {**self.assets, name: 0}
                with self.assertRaises(ManifestError):
                    validate_manifest(self.manifest, assets)

    def test_malformed_objects(self):
        for manifest in [None, [], {}, {**self.manifest, "anchors": [None]}]:
            with self.subTest(manifest=manifest):
                with self.assertRaises(ManifestError):
                    validate_manifest(manifest, self.assets)


if __name__ == "__main__":
    unittest.main()
