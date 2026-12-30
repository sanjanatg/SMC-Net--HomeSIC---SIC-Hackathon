"""Validation for the ZIP/JSON v1 manifest contract."""

from collections.abc import Mapping
import math
from typing import Any


class ManifestError(ValueError):
    """The manifest or its referenced assets do not satisfy the v1 contract."""


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ManifestError(f"{field} must be an integer >= {minimum}")
    return value


def _asset(value: Any, field: str, assets: Mapping[str, int]) -> str:
    if not isinstance(value, str) or not value:
        raise ManifestError(f"{field} must be a non-empty asset name")
    if value not in assets:
        raise ManifestError(f"{field} references missing asset: {value}")
    if type(assets[value]) is not int or assets[value] <= 0:
        raise ManifestError(f"{field} references an empty or invalid asset: {value}")
    return value


def validate_manifest(manifest: Any, asset_sizes: Mapping[str, int]) -> None:
    """Validate v1 or multi-slide v2 metadata against asset names and sizes.

    Raises ManifestError on the first violation. Image and audio decoding are
    separate checks performed by the media pipeline.
    """
    if not isinstance(manifest, dict):
        raise ManifestError("manifest must be an object")
    if manifest.get("version") == 2 and type(manifest["version"]) is int:
        slides = manifest.get("slides")
        if not isinstance(slides, list) or not slides:
            raise ManifestError("slides must be a non-empty list")
        previous = -1
        for index, slide in enumerate(slides):
            if not isinstance(slide, dict):
                raise ManifestError(f"slides[{index}] must be an object")
            frame = _integer(slide.get("frame"), f"slides[{index}].frame")
            if frame <= previous:
                raise ManifestError("slide frames must be sorted and unique")
            _asset(slide.get("file"), f"slides[{index}].file", asset_sizes)
            previous = frame
        if slides[0]["frame"] != 0:
            raise ManifestError("slides must start at frame 0")
        # Reuse the shared v1 timing, ROI, audio and anchor checks.
        validate_manifest({**manifest, "version": 1, "slide": slides[0]["file"]}, asset_sizes)
        count = manifest["frame_count"]
        if slides[-1]["frame"] >= count:
            raise ManifestError("slide frames must be below frame_count")
        anchor_frames = {anchor["frame"] for anchor in manifest["anchors"]}
        for slide in slides[1:]:
            if not {slide["frame"] - 1, slide["frame"]} <= anchor_frames:
                raise ManifestError("slide boundaries require anchors on both sides")
        cuts = manifest.get("shot_cuts", [])
        if not isinstance(cuts, list):
            raise ManifestError("shot_cuts must be a list")
        previous = 0
        for index, value in enumerate(cuts):
            frame = _integer(value, f"shot_cuts[{index}]", 1)
            if frame <= previous or frame >= count:
                raise ManifestError("shot_cuts must be sorted, unique and inside the video")
            if not {frame - 1, frame} <= anchor_frames:
                raise ManifestError("shot cuts require anchors on both sides")
            previous = frame
        return
    if "metadata" in manifest:
        from .semantic import validate_metadata
        try:
            validate_metadata(manifest["metadata"], _integer(manifest.get("frame_count"), "frame_count", 1) / 30)
        except ValueError as exc:
            raise ManifestError(str(exc)) from exc
    assets = asset_sizes
    if _integer(manifest.get("version"), "version", 1) != 1:
        raise ManifestError("unsupported manifest version")
    width = _integer(manifest.get("width"), "width", 1)
    height = _integer(manifest.get("height"), "height", 1)
    if _integer(manifest.get("fps"), "fps", 1) != 30:
        raise ManifestError("v1 requires 30 fps")
    frame_count = _integer(manifest.get("frame_count"), "frame_count", 1)
    if "duration_s" in manifest:
        duration = manifest["duration_s"]
        if (type(duration) not in (int, float) or not math.isfinite(duration)
                or not math.isclose(duration, frame_count / 30, rel_tol=0, abs_tol=1e-9)):
            raise ManifestError("duration_s must match frame_count / fps")

    box = manifest.get("speaker_box")
    if not isinstance(box, list) or len(box) != 4:
        raise ManifestError("speaker_box must be [x, y, width, height]")
    x = _integer(box[0], "speaker_box.x")
    y = _integer(box[1], "speaker_box.y")
    box_width = _integer(box[2], "speaker_box.width", 1)
    box_height = _integer(box[3], "speaker_box.height", 1)
    if x + box_width > width or y + box_height > height:
        raise ManifestError("speaker_box must fit within the frame")

    _asset(manifest.get("slide"), "slide", assets)
    _asset(manifest.get("audio"), "audio", assets)
    anchors = manifest.get("anchors")
    if not isinstance(anchors, list) or not anchors:
        raise ManifestError("anchors must be a non-empty list")
    previous = -1
    for index, anchor in enumerate(anchors):
        if not isinstance(anchor, dict):
            raise ManifestError(f"anchors[{index}] must be an object")
        frame = _integer(anchor.get("frame"), f"anchors[{index}].frame")
        if frame >= frame_count:
            raise ManifestError(f"anchors[{index}].frame must be below frame_count")
        if frame <= previous:
            raise ManifestError("anchor frames must be sorted and unique")
        _asset(anchor.get("file"), f"anchors[{index}].file", assets)
        previous = frame
    if anchors[0]["frame"] != 0 or anchors[-1]["frame"] != frame_count - 1:
        raise ManifestError("anchors must start at 0 and end at frame_count - 1")
