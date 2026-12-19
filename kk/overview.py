"""Owner-only projections. Reuse latest-only snapshot storage and W2 consent."""
import json
import re
from . import snapshot_diff as diff
from .graph import split_edge
from .protocol import require
from .guiding import AmbiguousRank, ranking

NECTAR = ("Comforting", "Motivating", "Satisfying", "Refreshing", "Invigorating")
SLOTS = ("King Beetle", "Moon", "Ant", "Shell", "Stick Bug", "Cog", "Star")


def label(x):
    return isinstance(x, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .'()&-]{0,63}", x)


def count(x):
    return type(x) is int and 0 <= x < 2**31


def validate(kind, data):
    require(type(data) is dict and (data or kind == "stock"))
    if kind == "stock":
        require(len(data) <= 512)
        for k, v in data.items():
            require(re.fullmatch(r"[A-Za-z0-9_-]{1,48}", k) and diff.quantity_ok(v))
        return
    require((kind == "overview" and set(data) <= {"field","nectar","planters","blender"})
            or (kind == "gear" and set(data) <= {"quests","amulets","shop","fieldPollen"}))
    if "fieldPollen" in data:
        sample = data["fieldPollen"]
        require(type(sample) is dict and set(sample) == {"roster", "amounts"})
        try:
            ranking(sample["roster"], sample["amounts"])
        except AmbiguousRank:
            pass  # Keep the rest of the snapshot.
        except ValueError:
            require(False)
    if "field" in data:
        require(label(data["field"]))
    for key, limit in (("nectar",5),("quests",48),("amulets",7)):
        items = data.get(key, {})
        require(type(items) is dict and len(items) <= limit)
        for k, v in items.items():
            if key == "nectar":
                require(k in NECTAR and count(v) and v <= 86400)
            elif key == "quests":
                require(label(k) and count(v))
            else:
                require(k in SLOTS and type(v) is dict and set(v) <= {"name","mods"} and "name" in v)
                require(label(v["name"]) and type(v.get("mods",[])) is list and len(v.get("mods",[])) <= 16)
                require(all(type(s) is str and 0 < len(s) <= 100 and s.isprintable() for s in v.get("mods",[])))
    for key, limit in (("planters",3),("shop",16)):
        rows = data.get(key, [])
        require(type(rows) is list and len(rows) <= limit)
        for row in rows:
            require(type(row) is dict and label(row.get("name")))
            if key == "planters":
                require(set(row) <= {"name","field","growth","nectar"} and label(row.get("field")))
                require("nectar" not in row or row["nectar"] in NECTAR)
                require("growth" not in row or count(row["growth"]) and row["growth"] <= 100)
            else:
                require(set(row) <= {"name","quality","nextUpdate","requirements","eligible"})
                require("eligible" not in row or type(row["eligible"]) is bool)
                for k in ("quality","nextUpdate"):
                    require(k not in row or count(row[k]) and (k != "quality" or row[k] <= 10000))
                req = row.get("requirements", [])
                require(type(req) is list and len(req) <= 8 and all(count(n) for n in req))
    if "blender" in data:
        b = data["blender"]
        require(type(b) is dict and set(b) <= {"name","count","start","remaining","estimate"})
        require(label(b.get("name")) and count(b.get("count")) and b["count"] > 0)
        require(all(count(v) for k,v in b.items() if k != "name"))
        require(b.get("estimate",0) <= b["count"])


def store(c, pid, sid, at, payload, ttl, *, allow_pollen=False):
    require(type(payload) is dict and payload and set(payload) <= {"overview","gear","stock"})
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",",":"))
    require(len(encoded.encode()) <= 120 * 1024)
    for kind, data in payload.items():
        validate(kind, data)
        if kind == "gear" and "fieldPollen" in data:
            require(allow_pollen, 403, "bag")
        if kind == "stock":
            data = {k:str(v) for k,v in data.items()}
        c.execute("""INSERT INTO w_snapshot VALUES(?,?,?,?,?,?)
          ON CONFLICT(pid,kind) DO UPDATE SET at=excluded.at,sid=excluded.sid,
          items=excluded.items,expires=excluded.expires WHERE excluded.at>w_snapshot.at""",
          (pid,kind,at,sid,json.dumps(data,ensure_ascii=False,separators=(",",":")),at+ttl))


def changes(uid, pid, rev, sid, previous, current, now):
    # Previous values come from the owner's tab, never from a history table.
    require(type(previous) is dict and set(previous)=={"pid","sid","rev","at","expires","items"})
    if (previous["pid"],previous["sid"],previous["rev"]) != (pid,sid,rev):
        return {}
    validate("stock", previous["items"])
    require(type(previous["at"]) is int and type(previous["expires"]) is int)
    if not 0 <= previous["at"] < current["at"] or previous["expires"] <= now or previous["expires"] > 2**40:
        return {}
    scope = diff.Scope("local",str(uid),pid,"w2-owner-read")
    keys = sorted(previous["items"].keys() | current["items"].keys())
    result = {}
    # Numeric IDs are a temporary bijection shared by both sides of each page.
    for offset in range(0,len(keys),128):
        names = keys[offset:offset+128]
        def page(row):
            items = {str(i+1):row["items"][k] for i,k in enumerate(names) if k in row["items"]}
            obj = dict(pid=pid,sid=sid,kind="inventory",at=row["at"],expires=row["expires"],items=items)
            return diff.from_page(dict(rev=rev,rows=[obj],next_cursor=None),scope=scope,kind="inventory",now=now)
        compared = diff.compare(page(previous),page(current),current_scope=scope,current_rev=rev,now=now)
        for row in compared["rows"]:
            if row["delta"] is not None:
                result[names[int(row["id"])-1]] = str(row["delta"])
    return result


def project(c, uid, latest, prefs, request, now):
    pid,sid = latest["pid"],latest["sid"]
    session = c.execute("SELECT rev,history FROM w_session WHERE pid=? AND sid=? AND expires>?",
                        (pid,sid,now)).fetchone()
    if not session or not prefs["stats"] or session["rev"] != prefs["rev"]:
        return False
    if not prefs["bag"]:
        latest.update(pollen=None,capacity=None,bag_percent=None)
    summary = request["view"] == "card"
    if not session["history"] or not prefs["history"]:
        return True
    if summary:
        points = c.execute(
            "SELECT at,honey,kind FROM w_point LEFT JOIN w_marker USING(sid,at) WHERE sid=? AND expires>? ORDER BY at DESC LIMIT 38",(sid,now)).fetchall()[::-1]
        latest["plot"] = [None if i and (at-points[i-1][0]>60 or split_edge(points[i-1][2],kind)) else honey
                          for i,(at,honey,kind) in enumerate(points)]
    if prefs["inventory"]:
        for row in c.execute("""SELECT * FROM w_snapshot WHERE pid=? AND sid=? AND expires>?
              AND kind IN ('overview','gear','stock') AND (kind='overview' OR ?=0)""",(pid,sid,now,summary)):
            obj = dict(row)
            items = obj["items"] = json.loads(row["items"])
            if row["kind"] == "gear" and "fieldPollen" in items:
                sample = items.pop("fieldPollen")
                if prefs["bag"]:
                    try:
                        items["guiding"] = ranking(sample["roster"], sample["amounts"])
                    except AmbiguousRank:
                        pass
            if row["kind"] == "stock":
                items = obj["items"] = {k:str(v) for k,v in items.items()}
            if summary:
                items = {k:v for k,v in items.items() if k in ("field","planters")}
            latest[row["kind"]] = dict(at=row["at"],expires=row["expires"],items=items)
            if row["kind"]=="stock" and "previous" in request:
                latest["changes"] = changes(uid,pid,prefs["rev"],sid,request["previous"],obj,now)
    return True


def stock_checksum(items):
    import zlib
    raw = "".join(f"{key}:{items[key]}\n" for key in sorted(items))
    return zlib.adler32(raw.encode("ascii"))


def reconstruct(c, pid, sid, started, at, now, frame):
    """Apply patches only inside the batch transaction. Version = (sid, sample t)."""
    require(type(frame) is dict and frame and set(frame) <= {"stock","gear","overview"})
    payload = {}
    for kind, change in frame.items():
        require(type(change) is dict and change and set(change) <= {"base","put","drop","checksum"})
        put, drop = change.get("put", {}), change.get("drop", [])
        require(type(put) is dict and type(drop) is list and len(drop) <= 512)
        require(all(type(k) is str for k in drop) and len(set(drop)) == len(drop))
        require(not set(drop).intersection(put))
        row = c.execute("SELECT sid,at,items,expires FROM w_snapshot WHERE pid=? AND kind=?",
                        (pid,kind)).fetchone()
        require(not row or row["at"] < at, 409, "stale")
        items = {}
        if "base" in change:
            base = change["base"]
            require(type(base) is int and 0 <= base < at-started)
            require(row and row["sid"] == sid and row["at"] == started+base
                    and row["expires"] > now, 412, "resync")
            items = json.loads(row["items"])
        for key in drop:
            require(key in items, 412, "resync")
            del items[key]
        items.update(put)
        validate(kind, items)
        if kind == "stock":
            require(all(type(v) is str for v in items.values()))
            require(type(change.get("checksum")) is int and
                    stock_checksum(items) == change["checksum"], 412, "resync")
        else:
            require("checksum" not in change)
        payload[kind] = items
    return payload


def compact(latest, rev, known):
    """Content versions, no server-side history. Replace entire changed buckets."""
    import hashlib
    require(type(known) is dict and len(known) <= 80)
    require(all(type(v) is str and len(v) == 32 for v in known.values()))
    versions = latest["versions"] = {}
    scope = [latest["pid"], latest["sid"], rev]
    for kind in ("stock","gear","overview"):
        snap = latest.get(kind)
        if not snap:
            continue
        groups = snap["items"]
        if kind == "stock":
            buckets = {}
            for key, value in groups.items():
                slot = str(hashlib.sha256(key.encode()).digest()[0] % 64)
                buckets.setdefault(slot, {})[key] = value
            groups = buckets
        changed = snap["items"] = {}
        for name, value in groups.items():
            key = kind + "/" + name
            data = json.dumps([scope,key,value], sort_keys=True, separators=(",",":"))
            versions[key] = hashlib.sha256(data.encode()).hexdigest()[:32]
            if known.get(key) != versions[key]:
                changed[name] = value
