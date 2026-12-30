"""Adaptive speaker anchor selection on normalized lecture video."""
from contextlib import suppress
from dataclasses import dataclass
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageStat
from .media import MediaError


@dataclass(frozen=True)
class Profile:
    drift: float
    max_gap: int


PROFILES = {
    "high": Profile(0.025, 15),
    "balanced": Profile(0.05, 30),
    "low": Profile(0.09, 90),
}


def visual_drift(left: Image.Image, right: Image.Image) -> float:
    """Mean absolute RGB difference, normalized to [0, 1]."""
    return sum(ImageStat.Stat(ImageChops.difference(left, right)).mean) / (3 * 255)


class LocalClipGate:
    """Optional local CLIP image embeddings. No weights are downloaded."""
    def __init__(self, model_path):
        from pathlib import Path
        if not Path(model_path).is_dir():
            raise ValueError("CLIP model must be an existing local directory")
        import torch
        from transformers import CLIPModel, CLIPProcessor
        self.torch = torch
        self.model = CLIPModel.from_pretrained(model_path, local_files_only=True).eval()
        self.processor = CLIPProcessor.from_pretrained(model_path, local_files_only=True)

    def embed(self, image):
        inputs = self.processor(images=image, return_tensors="pt")
        with self.torch.inference_mode():
            features = self.model.get_image_features(**inputs)
            if not isinstance(features, self.torch.Tensor):
                features = features.pooler_output
            return self.torch.nn.functional.normalize(features, dim=-1)

    def similarity(self, left, right):
        return float((left * right).sum())


CLIP_THRESHOLDS = {"high": 0.96, "balanced": 0.92, "low": 0.86}


def select_anchors(video, box, frame_count, profile="balanced", *, boundaries=(),
                   ffmpeg="ffmpeg", clip_model=None):
    """Compare each speaker thumbnail with the last selected anchor.

    Always preserve endpoints and both sides of slide or shot boundaries.
    """
    if profile not in PROFILES or type(frame_count) is not int or frame_count < 1:
        raise ValueError("invalid adaptive profile or frame count")
    settings = PROFILES[profile]
    mandatory = {0, frame_count - 1}
    for boundary in boundaries:
        if type(boundary) is not int or not 0 < boundary < frame_count:
            raise ValueError("boundary outside video")
        mandatory.update((boundary - 1, boundary))
    x, y, w, h = box
    width, height = 64, 64
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(video),
               "-vf", f"crop={w}:{h}:{x}:{y},scale={width}:{height}",
               "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    gate = LocalClipGate(clip_model) if clip_model else None
    with tempfile.TemporaryFile() as errors:
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors)
        except FileNotFoundError as exc:
            raise MediaError(f"Executable not found: {ffmpeg}") from exc
        selected, reference, index = [], None, 0
        try:
            assert process.stdout is not None
            while data := process.stdout.read(width * height * 3):
                if len(data) != width * height * 3:
                    raise MediaError("Incomplete speaker thumbnail")
                image = Image.frombytes("RGB", (width, height), data)
                embedding = gate.embed(image) if gate else None
                drifted = (reference is not None and
                           (gate.similarity(reference, embedding) < CLIP_THRESHOLDS[profile]
                            if gate else visual_drift(reference, image) >= settings.drift))
                if (index in mandatory or reference is None
                        or index - selected[-1] >= settings.max_gap
                        or drifted):
                    selected.append(index)
                    reference = embedding if gate else image
                index += 1
            if process.wait():
                errors.seek(0)
                raise MediaError(errors.read().decode(errors="replace"))
            if index != frame_count:
                raise MediaError("Thumbnail count differs from normalized video")
            return selected
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            if process.stdout:
                with suppress(OSError):
                    process.stdout.close()
