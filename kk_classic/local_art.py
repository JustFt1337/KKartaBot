"""Extract and verify pinned Classic rasters without executing AHK."""

import argparse
import base64
import hashlib
import re
import tempfile
from pathlib import Path
from urllib.request import urlopen

from PIL import Image

from .art import CATALOG

SOURCE = (
    "https://raw.githubusercontent.com/NatroTeam/NatroMacro/"
    "094f9c7b97e27f05e23f04beebecb7396bff5fd9/"
    "nm_image_assets/statmonitor/bitmaps.ahk"
)
PATTERN = re.compile(
    r'bitmaps\["pBM(\w+)"\]\s*:=\s*Gdip_BitmapFromBase64\("([A-Za-z0-9+/=]+)"\)'
)


def expected_pack():
    """Only entries from the pinned StatMonitor bitmap section."""
    return {
        key: (int(item["source"].rsplit("#L", 1)[1]), item)
        for key, item in CATALOG.items()
        if "/nm_image_assets/statmonitor/bitmaps.ahk#L" in item.get("source", "")
        and item.get("sha256")
    }


def extract(source, folder):
    lines = source.read_text(encoding="utf-8-sig").splitlines()
    pack = {}
    for key, (line, item) in expected_pack().items():
        if line > len(lines):
            raise ValueError(f"Missing bitmap line: {key}")
        match = PATTERN.fullmatch(lines[line - 1].strip())
        if not match or match[1].lower() != key:
            raise ValueError(f"Unexpected bitmap line: {key}")
        raw = base64.b64decode(match[2], validate=True)
        if hashlib.sha256(raw).hexdigest() != item["sha256"]:
            raise ValueError(f"Bitmap digest mismatch: {key}")
        pack[key] = raw
    # Validate the entire input before installing; later duplicate names
    # elsewhere in the AHK file are unrelated to the report pack.
    folder.mkdir(exist_ok=True, parents=True)
    for key, raw in pack.items():
        path = folder / (key + ".png")
        if not path.exists():
            path.write_bytes(raw)
        if path.read_bytes() != raw:
            raise ValueError(path.name)
        with Image.open(path) as im:
            if im.format != "PNG" or im.size != (
                CATALOG[key]["width"], CATALOG[key]["height"]
            ):
                raise ValueError(f"Unexpected image: {key}")
            im.verify()
    return list(pack)


def fetch_pack(folder):
    """Build-time fetch only. The runtime renderer is entirely offline."""
    with urlopen(SOURCE, timeout=30) as response:
        raw = response.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("Bitmap source exceeds size limit")
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "bitmaps.ahk"
        source.write_bytes(raw)
        return extract(source, folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--authorized",
        required=True,
        action="store_true",
        help="Use only for assets you have permission to use locally",
    )
    args = parser.parse_args()
    print("Local bitmaps verified:", len(extract(args.source, args.directory)))
