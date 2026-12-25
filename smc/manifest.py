"""Validation for the ZIP/JSON v1 manifest contract."""

from collections.abc import Iterable
from typing import Any


class ManifestError(ValueError):
    """The manifest or its referenced assets do not satisfy the v1 contract."""


def _integer(value: Any, field: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ManifestError(f"{field} must be an integer >= {minimum}")
    return value


def _asset(value: Any, field: str, assets: set[str]) -> str:
    if not isinstance(value, str) or not value:
        raise ManifestError(f"{field} must be a non-empty asset name")
    if value not in assets:
        raise ManifestError(f"{field} references missing asset: {value}")
    return value


def validate_manifest(manifest: Any, asset_names: Iterable[str]) -> None:
    """Validate v1 metadata against the names of assets in the package.

    Raises ManifestError on the first violation. Image and audio decoding are
    separate checks performed by the media pipeline.
    """
    if not isinstance(manifest, dict):
        raise ManifestError("manifest must be an object")
    assets = set(asset_names)
    if _integer(manifest.get("version"), "version", 1) != 1:
        raise ManifestError("unsupported manifest version")
    width = _integer(manifest.get("width"), "width", 1)
    height = _integer(manifest.get("height"), "height", 1)
    if _integer(manifest.get("fps"), "fps", 1) != 30:
        raise ManifestError("v1 requires 30 fps")
    frame_count = _integer(manifest.get("frame_count"), "frame_count", 1)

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
