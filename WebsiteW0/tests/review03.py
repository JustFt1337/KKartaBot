"""Supplement the disposable W0.2 review only. Never write into game-assets."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256, sha1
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

# Individually inspected alternate PNGs. Pinned Git blob identity, not a
# substitute for the original Roblox digest or redistribution permission.
BSSCALC_REF = "3a7087f202683abc7ad9d3d1685353cdc73c1b28"
ALTERNATES = {
    "planter:Red Clay Planter": ("RedClayPlanter.png", "e547c84e7b58540a0755cd14bbc1b47b3e30a903", 420),
    "planter:Tacky Planter": ("TackyPlanter.png", "8b030e490baeec7efc704ce03d3529250b14467c", 420),
    "planter:Hydroponic Planter": ("HydroponicPlanter.png", "c0d34f1212601525048a277cb719151a9d46f538", 420),
    "item:Treat": ("Treats.png", "888d63d0b2dff11835cba35556965d3cec78c7bf", 150),
}
def alternate(key):
    name, expected_blob, size = ALTERNATES[key]
    url = f"https://raw.githubusercontent.com/ConorG1247/BSSCalc/{BSSCALC_REF}/src/images/{name}"
    with urllib.request.urlopen(url,timeout=25) as response:
        data = response.read(4000001)
    if len(data) > 4000000:
        raise ValueError(f"Oversize image: {key}")
    blob = sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    if blob != expected_blob:
        raise ValueError(f"Alternate blob mismatch: {key}")
    with Image.open(BytesIO(data)) as original:
        if original.format != "PNG" or original.size != (size,size):
            raise ValueError((key,original.size,original.format))
        image = original.convert("RGBA")
        if image.getextrema()[3] != (0,255):
            raise ValueError(f"Missing alpha: {key}")
    digest = sha256(data).hexdigest()
    path = "private/hd-" + digest[:16] + ".png"
    Path(path).write_bytes(data)
    print("verified alternate raster",key,size,digest,expected_blob,flush=True)
    return key,path

def verify(key):
    if key in ALTERNATES:
        return alternate(key)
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
