"""Command-line entry point for the v1 encoder."""

import argparse
import json
import sys

from .encode import encode
from .media import MediaError


def parse_box(value: str) -> tuple[int, int, int, int]:
    try:
        box = tuple(int(part) for part in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected x,y,width,height") from exc
    if len(box) != 4:
        raise argparse.ArgumentTypeError("expected x,y,width,height")
    return box


def parse_rgb(value: str) -> tuple[int, int, int]:
    try:
        if len(value) != 6:
            raise ValueError
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected six hex digits, e.g. ffffff") from exc


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m smc")
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("encode", help="encode a fixed-ROI lecture")
    command.add_argument("source")
    command.add_argument("-o", "--output", required=True)
    command.add_argument("--roi", required=True, type=parse_box,
                         help="normalized x,y,width,height")
    command.add_argument("--slide-color", default=(255, 255, 255), type=parse_rgb,
                         help="blank slide color as six hex digits")
    command.add_argument("--ffmpeg", default="ffmpeg")
    command.add_argument("--ffprobe", default="ffprobe")
    args = parser.parse_args()
    try:
        report = encode(args.source, args.output, args.roi, slide_rgb=args.slide_color,
                        ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
    except (MediaError, ValueError, OSError) as exc:
        print(f"Encoding failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
