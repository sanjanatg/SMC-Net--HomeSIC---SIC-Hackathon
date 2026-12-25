"""Command-line entry point for the v1 codec."""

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


def parse_frames(value: str) -> list[int]:
    try:
        return [int(part) for part in value.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected comma-separated frame numbers") from exc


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
    slides = command.add_mutually_exclusive_group()
    slides.add_argument("--slide-frames", type=parse_frames,
                        help="v2 slide start frames, e.g. 0,450,900")
    slides.add_argument("--detect-slides", action="store_true",
                        help="experimental hard-cut detection for v2")
    command.add_argument("--ffmpeg", default="ffmpeg")
    command.add_argument("--ffprobe", default="ffprobe")
    decoder = commands.add_parser("decode", help="reconstruct a v1 package")
    decoder.add_argument("source")
    decoder.add_argument("-o", "--output", required=True)
    decoder.add_argument("--mode", choices=["hold"], default="hold")
    decoder.add_argument("--ffmpeg", default="ffmpeg")
    decoder.add_argument("--ffprobe", default="ffprobe")
    bench = commands.add_parser("benchmark", help="compare SMC with local H.264/H.265")
    bench.add_argument("source", help="original lecture used for encoding")
    bench.add_argument("package")
    bench.add_argument("-o", "--output", required=True, help="benchmark output directory")
    bench.add_argument("--ffmpeg", default="ffmpeg")
    bench.add_argument("--ffprobe", default="ffprobe")
    args = parser.parse_args()
    try:
        if args.command == "encode":
            report = encode(args.source, args.output, args.roi, slide_rgb=args.slide_color,
                            slide_frames=args.slide_frames, detect_slides=args.detect_slides,
                            ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
        elif args.command == "decode":
            from .decode import decode, DecodeError
            try:
                report = decode(args.source, args.output, mode=args.mode,
                                ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
            except DecodeError as exc:
                print(f"Decoding failed: {exc}", file=sys.stderr)
                return 1
        else:
            from .benchmark import benchmark
            from .decode import DecodeError
            try:
                report = benchmark(args.source, args.package, args.output,
                                   ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
            except DecodeError as exc:
                print(f"Benchmark failed: {exc}", file=sys.stderr)
                return 1
    except ModuleNotFoundError as exc:
        print(f"Missing dependency {exc.name}. Install requirements.txt.", file=sys.stderr)
        return 1
    except (MediaError, ValueError, OSError) as exc:
        print(f"{args.command} failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
