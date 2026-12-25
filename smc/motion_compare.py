"""Compare hold and local RIFE reconstruction on the same package."""

from contextlib import AbstractContextManager
import json
from pathlib import Path
import subprocess
import threading

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

from .decode import decode
from .media import _run
from .package import open_package
from .rife import NcnnRife


class DeviceMemory(AbstractContextManager):
    """Sample device-wide NVIDIA memory, including other applications."""

    def __init__(self, gpu: int):
        self.gpu = gpu
        self.samples = []
        self.stop = threading.Event()
        self.thread = None

    def _sample(self):
        try:
            result = subprocess.run([
                "nvidia-smi", "-i", str(self.gpu), "--query-gpu=memory.used",
                "--format=csv,noheader,nounits",
            ], capture_output=True, text=True, timeout=5, check=True)
            self.samples.append(int(result.stdout.strip().splitlines()[0]))
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            pass

    def __enter__(self):
        self._sample()

        def poll():
            while not self.stop.wait(0.3):
                self._sample()

        self.thread = threading.Thread(target=poll, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
        self._sample()

    def report(self):
        return {"baseline_mib": self.samples[0] if self.samples else None,
                "peak_mib": max(self.samples) if self.samples else None,
                "samples": len(self.samples), "scope": "device-wide nvidia-smi"}


def _frames(movie: Path, filters: str, size: tuple[int, int], ffmpeg: str):
    data = _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(movie),
                 "-vf", filters, "-fps_mode", "passthrough", "-f", "rawvideo",
                 "-pix_fmt", "rgb24", "-"])
    stride = size[0] * size[1] * 3
    if len(data) % stride:
        raise ValueError("Incomplete RGB frame")
    for start in range(0, len(data), stride):
        yield Image.frombytes("RGB", size, data[start:start + stride])


def _visual_proxies(movie: Path, box: list[int], anchors: set[int],
                    dimensions: tuple[int, int], ffmpeg: str) -> dict:
    x, y, w, h = box
    filters = f"crop={w}:{h}:{x}:{y},scale=96:54"
    previous = None
    differences, boundary_differences = [], []
    for index, frame in enumerate(_frames(movie, filters, (96, 54), ffmpeg)):
        if previous is not None:
            diff = sum(ImageStat.Stat(ImageChops.difference(frame, previous)).mean) / 3
            differences.append(diff)
            if index in anchors:
                boundary_differences.append(diff)
        previous = frame
    first = next(_frames(movie, "scale=320:180,select='eq(n,0)'", (320, 180), ffmpeg))
    draw = ImageDraw.Draw(first)
    width, height = dimensions
    draw.rectangle((int(x * 320 / width), int(y * 180 / height),
                    int((x + w) * 320 / width), int((y + h) * 180 / height)), fill=0)
    edges = first.convert("L").filter(ImageFilter.FIND_EDGES)
    return {
        "speaker_mean_adjacent_pixel_change": sum(differences) / max(1, len(differences)),
        "speaker_mean_anchor_boundary_change": (
            sum(boundary_differences) / max(1, len(boundary_differences))),
        "slide_edge_energy_first_frame": ImageStat.Stat(edges.crop((2, 2, 318, 178))).mean[0],
    }


def _contact_sheet(movies: list[Path], indices: list[int], filters: str,
                   size: tuple[int, int], ffmpeg: str, destination: Path):
    selection = "+".join(f"eq(n,{i})" for i in indices)
    width, height = size
    sheet = Image.new("RGB", (width * len(indices), (height + 22) * len(movies)), "white")
    draw = ImageDraw.Draw(sheet)
    for row, (name, movie) in enumerate(zip(("hold", "rife"), movies)):
        frames = list(_frames(movie, f"select='{selection}',{filters}", size, ffmpeg))
        if len(frames) != len(indices):
            raise ValueError("Contact sheet frame count mismatch")
        for col, (index, frame) in enumerate(zip(indices, frames)):
            top = row * (height + 22)
            draw.text((col * width + 4, top + 3), f"{name} frame {index}", fill="black")
            sheet.paste(frame, (col * width, top + 22))
    sheet.save(destination)


def compare_motion(package: str | Path, output_dir: str | Path, *,
                   rife_exe: str | Path, rife_model: str | Path, gpu: int = 0,
                   ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> dict:
    output = Path(output_dir).resolve()
    output.mkdir(parents=True, exist_ok=True)
    with open_package(package) as archive:
        manifest = archive.manifest
    count = manifest["frame_count"]
    anchors = [a["frame"] for a in manifest["anchors"]]
    box = manifest["speaker_box"]
    report = {"frame_count": count, "fps": manifest["fps"], "modes": {}}
    movies = []
    for mode in ("hold", "rife"):
        movie = output / f"{mode}.mp4"
        with DeviceMemory(gpu) as memory:
            if mode == "hold":
                result = decode(package, movie, ffmpeg=ffmpeg, ffprobe=ffprobe)
            else:
                with NcnnRife(rife_exe, rife_model, gpu) as backend:
                    result = decode(package, movie, mode="interpolate", interpolator=backend,
                                    ffmpeg=ffmpeg, ffprobe=ffprobe)
        seconds = result["decode_seconds"]
        report["modes"][mode] = {
            "decode_seconds": seconds, "frames_per_second": count / seconds,
            "gpu_memory": memory.report(),
            "visual_proxies": _visual_proxies(
                movie, box, set(anchors[1:]), (manifest["width"], manifest["height"]), ffmpeg),
        }
        movies.append(movie)
    # Include an anchor, a neighboring frame and a midpoint in the visual review.
    first_gap = next(((a, b) for a, b in zip(anchors, anchors[1:]) if b - a > 1), (0, 0))
    left, right = first_gap
    indices = {0, min(left + 1, count - 1), (left + right) // 2,
               max(0, right - 1), right, min(right + 1, count - 1)}
    if manifest["version"] == 2:
        for slide in manifest["slides"][1:]:
            cut = slide["frame"]
            indices.update((cut - 1, cut, min(cut + 1, count - 1)))
    indices = sorted(indices)
    _contact_sheet(movies, indices, "scale=320:180", (320, 180), ffmpeg,
                   output / "slides-review.png")
    x, y, w, h = box
    _contact_sheet(movies, indices, f"crop={w}:{h}:{x}:{y},scale=288:162", (288, 162),
                   ffmpeg, output / "speaker-review.png")
    report["notes"] = [
        "GPU memory is sampled device-wide and may include other applications.",
        "Pixel change and edge energy are visual proxies. Review the contact sheets and videos.",
        "RIFE uses local NCNN Vulkan v4 weights and batches each anchor interval.",
    ]
    (output / "motion-comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
