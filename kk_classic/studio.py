"""Offline Studio draft editor and synthetic-only preview. No account or transport dependency."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unicodedata


HERE = Path(__file__).resolve().parent
LIMIT = 16 * 1024
SCENES = ("session", "partial", "reference")


class DraftError(ValueError):
    pass


def fail_unless(condition, text):
    if not condition:
        raise DraftError(text)


def _unique(items):
    result = {}
    for key, value in items:
        fail_unless(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def decode(raw):
    fail_unless(type(raw) is bytes and 0 < len(raw) <= LIMIT, "layout limit: 16 KiB")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                          parse_constant=lambda _: (_ for _ in ()).throw(DraftError("nonfinite JSON value")))
    except (UnicodeDecodeError, RecursionError, json.JSONDecodeError) as err:
        raise DraftError("invalid bounded UTF-8 JSON") from err


def read_layout(path):
    with path.open("rb") as f:
        return decode(f.read(LIMIT + 1))


def base():
    return read_layout(HERE / "Classic.layout.json")


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def checked(layout):
    """Build a bounded immutable-by-convention copy from Classic plus only supported edits."""
    ref = base()
    fail_unless(type(layout) is dict and layout.keys() == ref.keys(), "layout keys")
    for key in ("schema", "canvas", "background", "style"):
        fail_unless(canonical(layout[key]) == canonical(ref[key]), "unsupported change: " + key)
    label = layout["name"]
    fail_unless(type(label) is str and 0 < len(label) <= 64 and label.strip() == label
                and all(unicodedata.category(c)[0] != "C" for c in label), "invalid draft name")
    desired = layout["widgets"]
    fail_unless(type(desired) is list and len(desired) == len(ref["widgets"]), "expected full Classic widget set")
    by_id = {}
    for entry in desired:
        fail_unless(type(entry) is dict and type(entry.get("id")) is str and entry["id"] not in by_id,
                    "invalid or repeated widget id")
        by_id[entry["id"]] = entry
    for target in ref["widgets"]:
        entry = by_id.get(target["id"])
        fail_unless(entry is not None and entry.keys() == target.keys(), "missing/unknown widget or fields")
        for key in ("id", "type", "source", "z", "w", "h"):
            fail_unless(type(entry[key]) is type(target[key]) and entry[key] == target[key],
                        "unsupported widget property: " + key)
        fail_unless(type(entry["visible"]) is bool, "visibility must be boolean")
        for axis, span, limit in (("x", "w", "width"), ("y", "h", "height")):
            n = entry[axis]
            fail_unless(type(n) is int and 0 <= n <= ref["canvas"][limit] - target[span],
                        "widget outside canvas")
            target[axis] = n
        target["visible"] = entry["visible"]
    fail_unless(any(w["visible"] for w in ref["widgets"]), "at least one widget must remain visible")
    ref["name"] = label
    return ref


def edit(layout, *, name=None, moves=(), hide=(), show=()):
    draft = checked(layout)
    if name is not None:
        draft["name"] = name
    widgets = {w["id"]: w for w in draft["widgets"]}
    changed = set()
    for item in moves:
        fields = item.split(":")
        fail_unless(len(fields) == 3 and fields[0] in widgets and fields[0] not in changed, "move must be id:x:y once")
        key, x, y = fields
        fail_unless(x.isascii() and y.isascii() and x.isdigit() and y.isdigit() and
                    len(x) <= 4 and len(y) <= 4, "move expects nonnegative integer coordinates")
        widgets[key].update(x=int(x), y=int(y))
        changed.add(key)
    changed.clear()
    for value, ids in ((False, hide), (True, show)):
        for key in ids:
            fail_unless(key in widgets and key not in changed, "duplicate, conflicting or unknown visibility change")
            changed.add(key)
            widgets[key]["visible"] = value
    return checked(draft)


def render_synthetic(layout, scene):
    fail_unless(scene in SCENES, "not a synthetic scene")
    fail_unless(not os.environ.get("KK_CLASSIC_ART"), "private artwork cannot be used in a Studio export")
    approved = checked(layout)
    from .contract import normalize
    from .fixture import encode, example, reference, short
    from .presentation import view
    from .render import render

    fixture = {"session": example, "partial": short, "reference": reference}[scene]()
    return render(view(*normalize(encode(fixture))), layout=approved)


def export(directory, layout, scene):
    directory = Path(directory)
    fail_unless(not directory.exists() and not directory.is_symlink(), "choose a new output directory")
    layout = checked(layout)
    data = (json.dumps(layout, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    png = render_synthetic(layout, scene)
    manifest = {"schema": "kk.studio-preview/1", "fixture": scene,
                "synthetic": True, "renderer": "kk_classic.render", "art_pack": "none",
                "layout_sha256": hashlib.sha256(data).hexdigest(),
                "png_sha256": hashlib.sha256(png).hexdigest()}
    # A failed render produces no output; never overwrite a previous export.
    directory.mkdir()
    try:
        with tempfile.TemporaryDirectory(dir=directory) as tmp:
            stage = Path(tmp)
            (stage / "layout.json").write_bytes(data)
            (stage / "synthetic-preview.png").write_bytes(png)
            (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            for name in ("layout.json", "synthetic-preview.png", "manifest.json"):
                (stage / name).rename(directory / name)
    except OSError:
        # Keep any already moved artifacts visible as incomplete; manifest is written last.
        raise
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new directory in an existing parent")
    parser.add_argument("--layout", type=Path, help="previous kk.theme/1 draft (default: Classic)")
    parser.add_argument("--name")
    parser.add_argument("--scene", choices=SCENES, default="partial")
    parser.add_argument("--move", action="append", default=[], metavar="ID:X:Y")
    parser.add_argument("--hide", action="append", default=[], metavar="ID")
    parser.add_argument("--show", action="append", default=[], metavar="ID")
    args = parser.parse_args()
    try:
        draft = edit(read_layout(args.layout) if args.layout is not None else base(),
                     name=args.name, moves=args.move, hide=args.hide, show=args.show)
        manifest = export(args.directory, draft, args.scene)
    except (OSError, ValueError, RecursionError) as err:
        parser.exit(2, f"Studio preview: {err}\n")
    print(json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    main()
