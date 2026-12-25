import os
import unittest

from PIL import Image, ImageDraw

from smc.decode import CropTimeline
from smc.rife import NcnnRife


class RecordingInterpolator:
    def __init__(self):
        self.intervals = []

    def prepare(self, left, right, steps):
        self.intervals.append(steps)

    def interpolate(self, left, right, position):
        return Image.blend(left, right, position)


class TimelineTests(unittest.TestCase):
    def test_prepare_once_and_preserve_cut_endpoints(self):
        crops = [Image.new("RGB", (8, 8), color) for color in ("red", "green", "blue")]
        backend = RecordingInterpolator()
        timeline = CropTimeline([0, 3, 4], crops, backend)
        timeline.crop_at(1)
        timeline.crop_at(2)
        self.assertIs(timeline.crop_at(3), crops[1])
        self.assertIs(timeline.crop_at(4), crops[2])
        self.assertEqual(backend.intervals, [3])

    def test_identical_crops_skip_runtime(self):
        image = Image.new("RGB", (64, 64), "white")
        with NcnnRife("unused", "unused") as backend:
            backend.prepare(image, image.copy(), 3)
            self.assertIs(backend.interpolate(image, image, 1 / 3), image)


@unittest.skipUnless(os.environ.get("SMC_RIFE_EXE") and os.environ.get("SMC_RIFE_MODEL"),
                     "Local RIFE executable and model are required")
class RifeIntegrationTests(unittest.TestCase):
    def test_local_rife_interval(self):
        crops = []
        for x in (8, 40):
            image = Image.new("RGB", (96, 64), "white")
            ImageDraw.Draw(image).ellipse((x, 16, x + 24, 40), fill="blue")
            crops.append(image)
        with NcnnRife(os.environ["SMC_RIFE_EXE"], os.environ["SMC_RIFE_MODEL"]) as backend:
            backend.prepare(*crops, 4)
            middle = backend.interpolate(*crops, 0.5)
            self.assertEqual(middle.size, crops[0].size)
            self.assertNotEqual(middle.tobytes(), crops[0].tobytes())
            self.assertNotEqual(middle.tobytes(), crops[1].tobytes())
