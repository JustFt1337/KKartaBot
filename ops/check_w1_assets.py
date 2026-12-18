"""Audit the W1 browser payload without accessing any private artwork or the network."""
import argparse
import base64
import binascii
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import sys


class AuditError(ValueError):
    pass


# Exact public W1 baseline files at KKartaBot 775d0e3611be0629885988357f55ad94b1b68a2e.
# These pins preserve baseline behavior; they do not prove fresh clearance for derivatives.
BASELINE = {
    "ecc7010268c9e7ebafe06f6a8a6859049b4007e044857830c4276db7d0535b97",
    "ce2463bfc1e37378b4315ae80f30c90ae0c5a3187cc443e15f2248a247209fb2",
    "2a2244a9fcdd6eaa0dba440221986d3ba1287db3f4708bc4d12e2c02164f53ec",
    "88e3493c2f6eadb2a880216dffffea7c97c73092c72b01ab4aac9226ec812caf",
}
HEX = re.compile(r"[0-9a-f]{64}")
PACK = re.compile(r"\s*const\s+kartaAssetPack\s*=\s*Object\.freeze\((\{.*\})\);\s*", re.S)
DATA = re.compile(rb"data:image/(?:jpeg|png|webp|gif);base64,([A-Za-z0-9+/=]+)", re.I)
MAX_BYTES = 16 * 1024 * 1024
MAX_BUNDLE = 128 * 1024 * 1024


def digest(b):
    return hashlib.sha256(b).hexdigest()


def obj_pairs(keys):
    values = {}
    for key, value in keys:
        if key in values:
            raise AuditError("duplicate key in manifest")
        values[key] = value
    return values


def parse(s):
    return json.loads(s, object_pairs_hook=obj_pairs)


def require(ok, message):
    if not ok:
        raise AuditError(message)


def is_hash(v):
    return isinstance(v, str) and HEX.fullmatch(v) is not None


def policy(repo):
    w0 = repo / "WebsiteW0"
    known = {}
    for e in parse((w0 / "asset-registry.json").read_text(encoding="utf-8"))["entries"]:
        require(isinstance(e.get("key"), str) and e["key"] not in known, "duplicate/missing source key")
        known[e["key"]] = e
    pins = parse((repo / "WebsiteW1" / "review-pins.json").read_text(encoding="utf-8"))
    require(isinstance(pins, dict), "invalid private pin catalogue")
    blocked = set()
    for entry in pins.values():
        require(isinstance(entry, list) and len(entry) == 2 and is_hash(entry[1]), "invalid private pin")
        blocked.add(entry[1])
    pack = PACK.fullmatch((w0 / "asset-pack.js").read_text(encoding="utf-8"))
    require(pack is not None, "invalid asset-pack snapshot")
    eligible = set(BASELINE)
    manifest = repo / "WebsiteW1/web-art-pins.json"
    if manifest.exists():
        scope = repo / "docs/W212/source-scope.csv"
        require(digest(scope.read_bytes()) == "ab0c2435ba120e4ef216ef61f46b0e8c87b3dd5525e2ca54ea9940e7b26bb4d9",
                "unexpected owner scope")
        outputs = parse(manifest.read_text(encoding="utf-8"))
        with scope.open(encoding="utf-8-sig", newline="") as src:
            rows = {r["key"]: r for r in csv.DictReader(src)}
        require(len(rows) == 372 and rows.keys() == outputs.keys(), "incomplete art manifest")
        for key, record in outputs.items():
            source = known[key]
            require(rows[key]["publication"] == "approved-web"
                    and source["rights"] != "blocked" and source["visualStatus"] in ("verified", "screened")
                    and record["sourceSha256"] == rows[key]["source_sha256"] == source["sha256"]
                    and is_hash(record["sha256"]) and record["sha256"] not in blocked,
                    "invalid approved web derivative: " + key)
            eligible.add(record["sha256"])
    for k, a in parse(pack.group(1)).items():
        e = known.get(k)
        require(isinstance(e, dict) and isinstance(a, dict), "unknown asset")
        require(e.get("rights") != "blocked" and e.get("visualStatus") != "conflict", "blocked asset: " + k)
        require(a.get("rights") == "approved" and a.get("visualStatus") == "verified", "unapproved asset: " + k)
        require(all(isinstance(a.get(f), str) and a[f].strip() for f in ("evidence", "reviewer")),
                "missing asset review record: " + k)
        require(is_hash(a.get("sourceSha256")) and a["sourceSha256"] == e.get("sha256"), "incorrect source pin: " + k)
        require(a["sourceSha256"] not in blocked, "review-only source: " + k)
        require(is_hash(a.get("sha256")), "invalid output pin: " + k)
        require(a["sha256"] not in blocked, "review-only derivative: " + k)
        eligible.add(a["sha256"])
    return eligible, blocked


def audit(repo, bundle):
    allowed, blocked = policy(repo)
    require(bundle.is_dir() and not bundle.is_symlink(), "invalid bundle path")
    require((bundle / "index.html").is_file(), "missing built index.html")
    counts, total = Counter(), 0
    observed = set()

    def check_bytes(blob, name):
        h = digest(blob)
        require(h not in blocked, f"private review artwork: {name}")
        require(h in allowed, f"unapproved image bytes: {name}")
        observed.add(h)
        counts["image occurrences"] += 1

    for p in sorted(bundle.rglob("*")):
        name = p.relative_to(bundle).as_posix()
        require(not p.is_symlink(), "symlink in bundle: " + name)
        require(not set(p.relative_to(bundle).parts) & {"review", "private", "private-art"}, "private path: " + name)
        if p.is_dir():
            continue
        require(p.is_file(), "unsupported artifact: " + name)
        size = p.stat().st_size
        require(size <= MAX_BYTES, "oversize artifact: " + name)
        total += size
        require(total <= MAX_BUNDLE, "bundle too large for audit")
        data = p.read_bytes()
        counts["files"] += 1
        if p.suffix.lower() not in {".js", ".css", ".html"}:
            check_bytes(data, name)
            continue
        data.decode("utf-8")
        # Clear fixtures and review cache wiring must not be embedded via the private build entry.
        require(b"const privateReview=" not in data, "private review manifest in " + name)
        for marker in re.finditer(rb"data:image/", data, re.I):
            m = DATA.match(data, marker.start())
            require(m is not None, "unsupported inline image representation in " + name)
            try:
                raw = base64.b64decode(m.group(1), validate=True)
            except (ValueError, binascii.Error) as err:
                raise AuditError("malformed image data URI in " + name) from err
            check_bytes(raw, name + " (embedded)")
    if (repo / "WebsiteW1/web-art-pins.json").exists():
        require(allowed - BASELINE <= observed, "missing approved artwork in W1 bundle")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--bundle", type=Path, help="Defaults to <root>/kk/w1")
    args = parser.parse_args()
    try:
        counts = audit(args.root, args.bundle or args.root / "kk" / "w1")
    except (OSError, KeyError, TypeError, ValueError) as err:
        print("W1 asset audit failed:", err, file=sys.stderr)
        return 1
    print(f"W1 asset audit passed: {counts['files']} files; {counts['image occurrences']} image occurrences")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
