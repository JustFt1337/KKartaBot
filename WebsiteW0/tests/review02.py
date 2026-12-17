"""Owner review only. Use on a disposable WebsiteW0 copy, never release this directory."""
import base64, json, concurrent.futures, hashlib, urllib.request, urllib.parse
from pathlib import Path
from io import BytesIO
from PIL import Image

def read(path):
    with urllib.request.urlopen("https://raw.githubusercontent.com/"+urllib.parse.quote(path),timeout=15) as response:
        return response.read(4000000)

def fetch(record):
    name, src, digest = record
    data=read(src)
    if hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError(name)
    (Path("private")/name).write_bytes(data)

if __name__=="__main__":
    config=json.loads(Path("tests/review02.json").read_text())
    Path("private").mkdir()
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch,config["sources"]))
    page=read("carterh1234/BSS-Hive-Builder/f1f7aeab1e2bdf8cbe5b6640a81ed6e2382e98c6/index.html").decode()
    gear=json.loads(page.split("const uploadedBeequipIcons=")[1].split("}")[0]+"}")
    for key,file in config["map"].items():
        if key.startswith("beequip:"):
            im=Image.open(BytesIO(base64.b64decode(gear[Path(file).stem].split(",")[1]))).convert("RGBA")
            im.crop(im.getbbox()).save(file)
    with open("review.js","a") as f:
        f.write("\nglobalThis.kartaPreview="+json.dumps(config["map"])+";")
