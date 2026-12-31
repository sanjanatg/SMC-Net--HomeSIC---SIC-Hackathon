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
    command.add_argument("--shot-cuts", type=parse_frames,
                         help="additional speaker shot cut frames for v2")
    command.add_argument("--slide-quality", type=int, default=100, help="WebP quality 1-100; 100 is lossless")
    command.add_argument("--audio-kbps", type=int, default=128, help="AAC target bitrate, 16-320 kbps")
    command.add_argument("--profile", choices=["high", "balanced", "low"],
                         help="adaptive visual gate profile (default uses fixed anchors)")
    command.add_argument("--clip-model", help="local CLIP model directory; requires --profile")
    command.add_argument("--metadata", help="JSON with timed dialogue and/or slide summaries")
    command.add_argument("--qwen-model", help="local Qwen2-VL model directory for slide topics")
    command.add_argument("--whisper-model", help="local faster-whisper model directory")
    command.add_argument("--ffmpeg", default="ffmpeg")
    command.add_argument("--ffprobe", default="ffprobe")
    decoder = commands.add_parser("decode", help="reconstruct a v1 package")
    decoder.add_argument("source")
    decoder.add_argument("-o", "--output", required=True)
    decoder.add_argument("--mode", choices=["hold", "rife"], default="hold")
    decoder.add_argument("--rife-exe")
    decoder.add_argument("--rife-model")
    decoder.add_argument("--gpu", type=int, default=0)
    decoder.add_argument("--ffmpeg", default="ffmpeg")
    decoder.add_argument("--ffprobe", default="ffprobe")
    bench = commands.add_parser("benchmark", help="compare SMC with local H.264/H.265")
    bench.add_argument("source", help="original lecture used for encoding")
    bench.add_argument("package")
    bench.add_argument("-o", "--output", required=True, help="benchmark output directory")
    bench.add_argument("--encode-report", help="JSON report saved from the SMC encode command")
    bench.add_argument("--ffmpeg", default="ffmpeg")
    bench.add_argument("--ffprobe", default="ffprobe")
    motion = commands.add_parser("compare-motion", help="compare hold with local RIFE")
    motion.add_argument("package")
    motion.add_argument("-o", "--output", required=True)
    motion.add_argument("--rife-exe", required=True)
    motion.add_argument("--rife-model", required=True)
    motion.add_argument("--gpu", type=int, default=0)
    motion.add_argument("--ffmpeg", default="ffmpeg")
    motion.add_argument("--ffprobe", default="ffprobe")
    evaluation = commands.add_parser("evaluate", help="compare aligned source and reconstructed video")
    evaluation.add_argument("source")
    evaluation.add_argument("reconstruction")
    evaluation.add_argument("--roi", required=True, type=parse_box)
    evaluation.add_argument("--ffmpeg", default="ffmpeg")
    inspect = commands.add_parser("inspect", help="print package manifest and asset sizes")
    inspect.add_argument("source")
    inspect.add_argument("-o", "--output", help="write inspection JSON to a file")
    args = parser.parse_args()
    try:
        if args.command == "encode":
            report = encode(args.source, args.output, args.roi, slide_rgb=args.slide_color,
                            slide_frames=args.slide_frames, detect_slides=args.detect_slides,
                            shot_cuts=args.shot_cuts, profile=args.profile,
                            metadata_path=args.metadata, whisper_model=args.whisper_model, clip_model=args.clip_model,
                            qwen_model=args.qwen_model, audio_kbps=args.audio_kbps, slide_quality=args.slide_quality,
                            ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
        elif args.command == "evaluate":
            from .evaluate import evaluate
            report = evaluate(args.source, args.reconstruction, args.roi, ffmpeg=args.ffmpeg)
        elif args.command == "inspect":
            from .package import open_package
            from .manifest import validate_manifest
            with open_package(args.source) as package:
                validate_manifest(package.manifest, package.sizes)
                report = {"manifest": package.manifest, "asset_bytes": package.sizes}
        elif args.command == "decode":
            from .decode import decode, DecodeError
            from contextlib import nullcontext
            if args.mode == "rife":
                if not args.rife_exe or not args.rife_model:
                    parser.error("--mode rife requires --rife-exe and --rife-model")
                from .rife import NcnnRife
                backend = NcnnRife(args.rife_exe, args.rife_model, args.gpu)
            else:
                backend = nullcontext(None)
            try:
                with backend as interpolator:
                    report = decode(args.source, args.output,
                                    mode="interpolate" if args.mode == "rife" else "hold",
                                    interpolator=interpolator,
                                    ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
            except DecodeError as exc:
                print(f"Decoding failed: {exc}", file=sys.stderr)
                return 1
        elif args.command == "compare-motion":
            from .motion_compare import compare_motion
            report = compare_motion(args.package, args.output, rife_exe=args.rife_exe,
                                    rife_model=args.rife_model, gpu=args.gpu,
                                    ffmpeg=args.ffmpeg, ffprobe=args.ffprobe)
        else:
            from .benchmark import benchmark
            from .decode import DecodeError
            try:
                report = benchmark(args.source, args.package, args.output,
                                   ffmpeg=args.ffmpeg, ffprobe=args.ffprobe,
                                   encode_report=args.encode_report)
            except DecodeError as exc:
                print(f"Benchmark failed: {exc}", file=sys.stderr)
                return 1
    except ModuleNotFoundError as exc:
        print(f"Missing dependency {exc.name}. Install requirements.txt.", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"{args.command} failed: {exc}", file=sys.stderr)
        return 1
    except (MediaError, ValueError, OSError) as exc:
        print(f"{args.command} failed: {exc}", file=sys.stderr)
        return 1
    if args.command == "inspect" and args.output:
        from pathlib import Path
        Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    else:
        print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
