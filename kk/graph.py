"""Profile history in UTC. All amounts stay decimal strings until display."""

import base64
import io
import os
from functools import lru_cache
from kk_classic.art import raster
import hashlib
import json
from kk_classic.metrics import delta, ratio
from .protocol import require

BUFFS = set(
    "haste focus redboost blueboost whiteboost inspire bombcombo balloonaura melody bear babylove jbshare guiding honeymark pollenmark festivemark".split()
)
EVENTS = (
    "disconnect",
    "reconnect",
    "teleport",
    "server_hop",
    "manual_stop",
    "unknown_gap",
)


def attributes(p):
    require("phase" not in p or p["phase"] in ("gather", "convert", "other"))
    levels = p.get("buffs", {})
    require(type(levels) is dict and levels.keys() <= BUFFS)
    require(all(type(v) is int and 0 <= v <= 10000 for v in levels.values()))
    return json.dumps(levels, separators=(",", ":")) if levels else None


def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS w_activity(
      sid TEXT, at INTEGER, phase TEXT, buffs TEXT, PRIMARY KEY(sid,at),
      FOREIGN KEY(sid,at) REFERENCES w_point(sid,at) ON DELETE CASCADE)""")
    # Additive extension, including on volumes without the optional scheduler.
    c.execute("""CREATE TABLE IF NOT EXISTS w_marker(
      sid TEXT, at INTEGER, kind TEXT NOT NULL, PRIMARY KEY(sid,at),
      FOREIGN KEY(sid,at) REFERENCES w_point(sid,at) ON DELETE CASCADE)""")


def split_edge(a, b):
    return a in (
        "disconnect",
        "server_hop",
        "teleport",
        "manual_stop",
        "unknown_gap",
    ) or b in ("reconnect", "unknown_gap")


@lru_cache(maxsize=32)
def icon(folder, name):
    asset = raster(folder, "boost" if name.endswith("boost") else name, 40)
    if asset:
        stream = io.BytesIO()
        asset.save(stream, format="PNG")
        return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode(
            "ascii"
        )


def icons():
    folder = os.getenv("KK_CLASSIC_ART")
    if not folder:
        return {}
    return {name: src for name in sorted(BUFFS) if (src := icon(folder, name))}


def compact(result, known):
    """Client keeps only the chunks named by the new manifest, including on expiry."""
    require(
        type(known) is list
        and len(known) <= 49
        and all(type(k) is str and len(k) == 32 for k in known)
    )
    if not known:
        result["icons"] = icons()
    chunks = {}
    for point in result.pop("points"):
        chunks.setdefault(point[0] // 3600, []).append(point)
    result["manifest"] = []
    changed = result["chunks"] = {}
    for chunk in chunks.values():
        raw = json.dumps(chunk, separators=(",", ":"), sort_keys=True).encode()
        key = hashlib.sha256(raw).hexdigest()[:32]
        result["manifest"].append(key)
        if key not in known:
            changed[key] = chunk
    return result


def history(c, pid, consent, now, hours):
    require(type(hours) is int and hours in (0, 1, 3, 6, 12, 24, 48))
    require(consent["stats"] and consent["history"], 403, "consent")
    latest = c.execute(
        """SELECT sid,last_at FROM w_session WHERE pid=? AND history=1
        AND rev=? AND expires>? AND last_at IS NOT NULL ORDER BY last_at DESC LIMIT 1""",
        (pid, consent["rev"], now),
    ).fetchone()
    if not latest:
        return dict(points=[], events=[], coverage=None)
    sid, end = latest
    start = max(now - 172800, end - (hours or 48) * 3600)
    rows = c.execute(
        """SELECT x.sid,x.at,x.honey,x.pollen,x.capacity,m.kind,a.phase,a.buffs
        FROM w_session s JOIN w_point x ON s.sid=x.sid
        LEFT JOIN w_marker m ON m.sid=x.sid AND m.at=x.at
        LEFT JOIN w_activity a ON a.sid=x.sid AND a.at=x.at
        WHERE s.pid=? AND s.rev=? AND s.history=1 AND s.expires>? AND x.expires>?
        AND x.at BETWEEN ? AND ? AND (? OR s.sid=?) ORDER BY x.at,x.sid""",
        (pid, consent["rev"], now, now, start, end, hours, sid),
    )
    points, events = [], []
    covered = 0
    prev = None
    phases = {}
    for connection, at, honey, pollen, capacity, kind, phase, levels in rows:
        rate = None
        gap = False
        if prev:
            dt = at - prev[1]
            gap = connection != prev[0] or not 0 < dt <= 60 or split_edge(prev[3], kind)
            name = prev[4] if not gap and prev[4] else "unknown"
            phases[name] = phases.get(name, 0) + dt
            if gap:
                events.append([prev[1], "unknown_gap", at])
            elif honey is not None and prev[2] is not None:
                change = delta(prev[2], honey)
                rate = ratio(change, dt)
                covered += dt
        if kind:
            events.append([at, kind, at])
        bag = (
            ratio(100 * int(pollen), int(capacity))
            if consent["bag"] and pollen and capacity
            else None
        )
        points.append(
            [
                at,
                honey,
                str(rate) if rate is not None else None,
                str(bag) if bag is not None else None,
                gap,
                phase,
                json.loads(levels) if levels else None,
            ]
        )
        prev = connection, at, honey, kind, phase
    if consent["diagnostics"] and points:
        events.extend(
            [at, "reported", at]
            for (at,) in c.execute(
                """SELECT at FROM w_incident WHERE pid=? AND expires>? AND at BETWEEN ? AND ?
            AND reason IN ('disconnect','kick')""",
                (pid, now, points[0][0] if points else end, end),
            )
        )
    span = end - points[0][0] if points else 0
    return dict(
        points=points,
        events=sorted(events),
        phases=phases,
        coverage=covered / span if span else None,
    )
