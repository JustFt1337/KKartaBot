"""Fetch the pinned public preview files for private inspection only.
python fetch_review.py /path/outside/repository [path/to/HivePulse.html]
This tool neither approves assets nor adds them to release builds.
"""
import base64
import hashlib
import json
import re
import sys
import urllib.request
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from review_cache import review

ORIGINS = {"tr.rbxcdn.com", "bssmvalues.com", "wikiassets.net", "raw.githubusercontent.com"}

class DirectOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

def obtain(e, target, html):
    name=e.get("assetId") or e["auditKey"]
    if not re.fullmatch(r"[a-zA-Z0-9._-]+",name) or name in (".",".."):
        raise ValueError("Invalid input name")
    path=target/name
    if path.is_symlink():
        raise ValueError("Unexpected symlink")
    verify=lambda b:hashlib.sha256(b).hexdigest()==e["sha256"]
    if path.exists() and verify(path.read_bytes()):
        return True
    url=e["reviewSource"]
    try:
        if name=="BluePack" and html:
            data=base64.b64decode(re.search(r"data:image/png;base64,([A-Za-z0-9+/=]+)",html)[1])
        else:
            u=urlparse(url)
            if u.scheme!="https" or u.netloc not in ORIGINS:
                return False
            with urllib.request.build_opener(DirectOnly).open(url,timeout=25) as r:
                data=r.read(16777217)
        if not verify(data):
            return False
        path.write_bytes(data)
        return True
    except (OSError,ValueError,TypeError):
        return False

if __name__=="__main__":
    if len(sys.argv) not in (2,3):
        raise SystemExit(__doc__)
    root=Path(sys.argv[1]).resolve()
    src=Path(__file__).resolve().parent
    if root.is_relative_to(src) or any((root/x).exists() for x in (".git","asset-pack.js")):
        raise SystemExit("Use a separate private folder outside WebsiteW0")
    html=Path(sys.argv[2]).read_text(encoding="utf-8") if len(sys.argv)>2 else ""
    target=root/"source"
    target.mkdir(exist_ok=True,parents=True)
    records=json.loads((src/"asset-registry.json").read_text(encoding="utf-8"))["entries"]
    unique={e.get("assetId") or e["auditKey"]:e for e in records}
    with ThreadPoolExecutor(4) as pool:
        ok=list(pool.map(lambda e:obtain(e,target,html),unique.values()))
    print("Unavailable or changed:",[k for k,v in zip(unique,ok) if not v])
    review(target,root/"overlay")
