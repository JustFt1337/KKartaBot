"""Supplement the disposable W0.2 review only. Never write into game-assets."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from io import BytesIO
import json
import urllib.request
from PIL import Image

keys = [
    "planter:Red Clay Planter", "planter:Tacky Planter", "planter:Hydroponic Planter",
    "item:Treat", "field:Clover Field",
    *("amulet:" + name + " Amulet" for name in (
        "King Beetle", "Moon", "Supreme Ant", "Supreme Shell", "Diamond Stick Bug",
        "Supreme Cog", "Supreme Star")),
    *("nectar:" + name for name in (
        "Comforting", "Refreshing", "Invigorating", "Satisfying", "Motivating"))
]
registry = json.loads(Path("asset-registry.js").read_text().split(" = ",1)[1].strip().rstrip(";"))
entries = {e["key"]: e for e in registry["entries"]}

def verify(key):
    e = entries[key]
    url = e["reviewSource"]
    if e["visualStatus"] != "verified" or not url.startswith("https://tr.rbxcdn.com/"):
        raise ValueError(key)
    with urllib.request.urlopen(url,timeout=25) as response:
        data = response.read(4000000)
    digest = sha256(data).hexdigest()
    if digest != e["sha256"]:
        print("quarantine",key,digest,len(data))
        Path("private/candidate-" + e["assetId"] + ".png").write_bytes(data)
        return None
    image = Image.open(BytesIO(data)).convert("RGBA")
    if image.size != (420,420) or image.getextrema()[3] != (0,255):
        raise ValueError((key,image.size,image.getextrema()[3]))
    path = "private/hd-" + e["sha256"][:16] + ".png"
    Path(path).write_bytes(data)
    print("verified raster",key,image.getbbox(),flush=True)
    return key,path

if __name__ == "__main__":
    with ThreadPoolExecutor(5) as pool:
        mapping = dict(filter(None,pool.map(verify,keys)))
    required = set(keys[:4])
    if not required.issubset(mapping):
        raise RuntimeError("Required HD assets not verified: " + ", ".join(sorted(required - mapping.keys())))
    print("Verified HD assets:", len(mapping), "of", len(keys), flush=True)
    with open("review.js","a") as out:
        out.write("\nObject.assign(globalThis.kartaPreview," + json.dumps(mapping) + ");\n")
