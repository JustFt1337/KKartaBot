"""Build-time local pack importer; does not grant or infer rights.

Usage: python assets_pipeline.py approvals.json /path/to/authorized-input
Approvals are [{key,file,rights:"approved",visualStatus:"verified",evidence,reviewer,sourceSha256}].
No network fetch or proxy. Only use images you have permission to redistribute.
"""
import hashlib
import io
import json
import re
import sys
from pathlib import Path
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent

def build(approvals, source, root=ROOT):
    registry = json.loads((root / "asset-registry.json").read_text(encoding="utf-8"))
    known = {x["key"]: x for x in registry["entries"]}
    source = source.resolve()
    target = root / "game-assets"
    pack = {}
    pending = []
    for a in approvals:
        key = a["key"]
        if key not in known or key in pack:
            raise ValueError(f"Unknown or duplicate key: {key}")
        if (a.get("rights"), a.get("visualStatus")) != ("approved", "verified") or any(not isinstance(a.get(k),str) or not a[k].strip() for k in ("reviewer","evidence")):
            raise ValueError(f"Approval and review required: {key}")
        path = (source / a["file"]).resolve()
        if not path.is_relative_to(source) or path.stat().st_size > 16 * 1024 * 1024:
            raise ValueError(f"Invalid source: {key}")
        if known[key]["visualStatus"]=="conflict":
            raise ValueError(f"Unresolved mapping: {key}")
        raw=path.read_bytes()
        source_hash=hashlib.sha256(raw).hexdigest()
        if source_hash != a.get("sourceSha256") or source_hash != known[key]["sha256"]:
            raise ValueError(f"Review does not match these bytes: {key}")
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in {"PNG", "WEBP"} or getattr(im, "n_frames", 1) != 1 or max(im.size) > 4096:
                raise ValueError(f"Unsupported image: {key}")
            im = ImageOps.exif_transpose(im).convert("RGBA")
            im.thumbnail((512, 512), Image.Resampling.LANCZOS)
            if min(im.size) < 16:
                raise ValueError(f"Image too small: {key}")
            minimum, maximum = im.getchannel("A").getextrema()
            if maximum == 0:
                raise ValueError(f"Empty image: {key}")
            alpha = minimum < 255
            if known[key]["category"] == "Bee Faces" and (minimum > 8 or maximum < 128):
                raise ValueError(f"Bee face needs transparent silhouette: {key}")
            b = io.BytesIO()
            im.save(b, "WEBP", lossless=True, method=6)
            data = b.getvalue()
            digest = hashlib.sha256(data).hexdigest()
            name = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-") + "-" + digest[:12] + ".webp"
            pack[key] = dict(path="game-assets/" + name, width=im.width, height=im.height,
                             alpha=alpha, sha256=digest, rights="approved", visualStatus="verified",
                             sourceSha256=source_hash, evidence=a["evidence"], reviewer=a["reviewer"])
            pending.append((target / name, data))
    target.mkdir(exist_ok=True)
    for path, data in pending:
        if not path.exists() or path.read_bytes()!=data:
            tmp=path.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)
    for name, value in [("asset-pack.js", "const kartaAssetPack = Object.freeze(" + json.dumps(pack, ensure_ascii=False) + ");\n"),
                        ("asset-registry.js", "const kartaAssetRegistry = " + json.dumps(registry, ensure_ascii=False) + ";\n")]:
        tmp = root / (name + ".tmp")
        tmp.write_text(value, encoding="utf-8")
        tmp.replace(root / name)
    return pack

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    print("Approved assets:", len(build(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), Path(sys.argv[2]))))
