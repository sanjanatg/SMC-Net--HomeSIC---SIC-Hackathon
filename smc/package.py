"""Read v1 ZIP/JSON and experimental v2 MessagePack/Zstandard packages."""

from contextlib import contextmanager
import json
from pathlib import Path
from zipfile import ZipFile


V2_MAGIC = b"SMC2"


class Package:
    def __init__(self, manifest: dict, sizes: dict[str, int], read):
        self.manifest = manifest
        self.sizes = sizes
        self.read = read


@contextmanager
def open_package(path: str | Path):
    with Path(path).open("rb") as stream:
        magic = stream.read(len(V2_MAGIC))
        if magic == V2_MAGIC:
            import msgpack
            import zstandard
            packed = zstandard.ZstdDecompressor().decompress(stream.read())
            payload = msgpack.unpackb(packed, raw=False)
            assets = payload["assets"]
            yield Package(payload["manifest"], {k: len(v) for k, v in assets.items()},
                          assets.__getitem__)
        else:
            stream.seek(0)
            with ZipFile(stream) as archive:
                manifest = json.loads(archive.read("manifest.json"))
                sizes = {entry.filename: entry.file_size for entry in archive.infolist()}
                yield Package(manifest, sizes, archive.read)


def write_v2(path: Path, manifest: dict, assets: list[Path]) -> int:
    """Write a v2 package and return the logical MessagePack manifest size."""
    import msgpack
    import zstandard
    payload = {"manifest": manifest, "assets": {f.name: f.read_bytes() for f in assets}}
    packed = msgpack.packb(payload, use_bin_type=True)
    path.write_bytes(V2_MAGIC + zstandard.ZstdCompressor(level=3).compress(packed))
    return len(msgpack.packb(manifest, use_bin_type=True))
