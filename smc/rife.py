"""Optional local RIFE v4 NCNN/Vulkan interpolation backend."""

from pathlib import Path
import subprocess
import tempfile

from PIL import Image


class RifeError(RuntimeError):
    """The local RIFE executable could not produce an interval."""


class NcnnRife:
    """Batch one anchor interval per RIFE process; use as a context manager."""

    def __init__(self, executable: str | Path, model: str | Path, gpu: int = 0):
        self.executable = str(Path(executable).resolve())
        self.model = str(Path(model).resolve())
        self.gpu = gpu
        self._temporary = None
        self._steps = 0
        self._same = False
        self._left = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        if self._temporary is not None:
            self._temporary.cleanup()
            self._temporary = None

    def prepare(self, left: Image.Image, right: Image.Image, steps: int) -> None:
        self.close()
        self._steps = steps
        self._left = left
        self._same = left.size == right.size and left.tobytes() == right.tobytes()
        if self._same:
            return
        if left.size != right.size or steps < 2:
            raise RifeError("RIFE requires equal-sized crops and at least two steps")
        self._temporary = tempfile.TemporaryDirectory(prefix="smc-rife-")
        root = Path(self._temporary.name)
        inputs, outputs = root / "input", root / "output"
        inputs.mkdir()
        outputs.mkdir()
        left.save(inputs / "000000.png")
        right.save(inputs / "000001.png")
        # NCNN maps output i to input position i * 2 / (2 * steps).
        command = [self.executable, "-i", str(inputs), "-o", str(outputs),
                   "-n", str(2 * steps), "-m", self.model, "-g", str(self.gpu),
                   "-j", "1:1:1", "-f", "%06d.png"]
        try:
            result = subprocess.run(command, capture_output=True, text=True, check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            self.close()
            raise RifeError(f"RIFE failed: {getattr(exc, 'stderr', None) or exc}") from exc
        if not (outputs / f"{steps + 1:06d}.png").is_file():
            self.close()
            raise RifeError(f"RIFE did not produce the requested interval: {result.stderr}")

    def interpolate(self, left: Image.Image, right: Image.Image,
                    position: float) -> Image.Image:
        if self._same:
            return self._left
        if self._temporary is None:
            raise RifeError("RIFE interval has not been prepared")
        step = round(position * self._steps)
        path = Path(self._temporary.name) / "output" / f"{step + 1:06d}.png"
        with Image.open(path) as image:
            return image.convert("RGB")
