"""Audit an external W2 review overlay. Never publish or copy private bytes."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys
from PIL import Image

root = Path(__file__).resolve().parents[1]
overlay = Path(sys.argv[1]).resolve(strict=True)
out = Path(sys.argv[2])
out.mkdir(exist_ok=True, parents=True)


def read(path):
    return json.loads((root / path).read_text())


registry = {x["key"]: x for x in read("WebsiteW0/asset-registry.json")["entries"]}
pins = read("WebsiteW1/review-pins.json")
avatars = read("kk/avatars.json")
approved = read("kk/avatar_assets.json")
sources = {f: src for f, src, _ in read("WebsiteW0/tests/review02.json")["sources"]}
visual = read("WebsiteW1/visual-review.json")
assert Counter(x.split(":")[0] for x in avatars) == {"bee3d": 46, "npc": 13, "cub": 12}
assert len(pins) == 188
rows, pixels = [], set()
for key, (file, expected) in list(pins.items()) + [
    ("npc:Stick Bug", ("private/stick-bug.webp", registry["npc:Stick Bug"]["sha256"]))
]:
    path = (overlay / file).resolve(strict=True)
    assert path.is_relative_to(overlay)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, key
    with Image.open(path) as img:
        raster = img.convert("RGBA")
        identity = (raster.size, hashlib.sha256(raster.tobytes()).digest())
        assert identity not in pixels, key
        pixels.add(identity)
    logical = key.removeprefix("model:")
    item = registry[logical]
    source = sources.get(path.name)
    if key.startswith("beequip:"):
        source = "carterh1234/BSS-Hive-Builder/f1f7aeab1e2bdf8cbe5b6640a81ed6e2382e98c6/index.html"
    if key.startswith("planter:") or key == "item:Treat":
        source = "ConorG1247/BSSCalc/3a7087f202683abc7ad9d3d1685353cdc73c1b28/src/images"
    decision = visual.get(key, {})
    reviewed = decision.get("sha256") == expected and decision.get("inspected") is True
    if key == "npc:Stick Bug":
        assert not item["assetId"] and approved.get(logical) != "2569370995"
    rows.append(dict(key=key, avatar_id=logical if logical in avatars else "",
                     name=item["name"], category=item["category"], web=file, sha256=expected,
                     checksum="match", visual="inspected" if reviewed else "pending",
                     width=raster.width, height=raster.height,
                     transparency=raster.getchannel("A").getextrema()[0] < 255,
                     note=decision.get("note", "") if reviewed else "",
                     native_review=decision.get("native", "") if reviewed else "",
                     preferred_review_sha=decision.get("reviewWebp", "") if reviewed else "",
                     runtime="untested", source=source or item["source"],
                     candidate_id=item.get("assetId") or "", id_source=item["source"],
                     approved_id=approved.get(logical, ""), permission="private review only"))
assert {x["avatar_id"] for x in rows if x["avatar_id"]} == set(avatars)
assert len({x["sha256"] for x in rows}) == len(rows)
assert all(k in avatars and isinstance(v, str) and v.isdecimal() and int(v)>0 for k,v in approved.items())
for filename, items in [("images-188.csv", rows[:-1]), ("avatars-71.csv", [x for x in rows if x["avatar_id"]])]:
    with (out / filename).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(items)
