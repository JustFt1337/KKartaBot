"""W2. Only called inside the account writer transaction. All times UTC seconds."""

import asyncio
import hashlib
import logging
import json
import os
import re
import secrets
import shutil
import sqlite3
from contextlib import suppress
from dataclasses import dataclass

from aiohttp.web import AppKey

from kk_classic.metrics import delta, ratio, segments
from . import rights, overview, snapshot_diff, graph
from .protocol import Error, require


@dataclass(frozen=True)
class Policy:
    detail: int = 48 * 3600
    hourly: int = 30 * 86400
    sessions: int = 30 * 86400
    diagnostics: int = 7 * 86400
    snapshots: int = 30 * 86400
    live: int = 300
    cleanup: int = 900
    portion: int = 500
    reserve: int = 128 * 1024 * 1024


DATABASE = AppKey("w2_db", object)
P = Policy()
FLAGS = ("stats", "history", "bag", "inventory", "diagnostics")
DEVICE = (
    "diagnostic-permissions",
    "permissions",
    "sessions",
    "batches",
    "end",
    "incidents",
)
WEB = (
    "graph",
    "preferences",
    "consent",
    "latest",
    "sessions-list",
    "range",
    "snapshots",
    "reports",
    "erase",
    "export",
)


def pilot():
    return (os.getenv("KK_MODE") == "telegram" and os.getenv("KK_W2_PILOT") == "1"
            and bool(os.getenv("KK_W2_OWNER_UID") or os.getenv("KK_OWNER_KKID")) and bool(os.getenv("KK_W2_PROFILES")))


def delivery_pilot():
    return pilot() and os.getenv("KK_W26_DELIVERY") == "1"


def permitted(c, uid, pid=None):
    if os.getenv("KK_MODE") != "telegram":
        return enabled()
    if not pilot():
        return False
    account = rights.one(c, """SELECT kkid FROM users WHERE uid=? AND username='JustFt'
                       AND role='owner' AND state='active'""", uid)
    if not account:
        return False
    expected = os.getenv("KK_W2_OWNER_UID")
    if expected:
        if uid != expected:
            return False
    elif str(account["kkid"]) != os.getenv("KK_OWNER_KKID"):
        return False
    if pid is None:
        return True
    allowed = os.environ["KK_W2_PROFILES"]
    if allowed == "owner-active":
        return bool(rights.one(c, "SELECT 1 FROM profiles WHERE uid=? AND pid=? AND active=1", uid, pid))
    return pid in allowed.split(",")


def enabled():
    if pilot():
        return True
    return os.getenv("KK_MODE") == "local" and os.getenv("KK_W2_LAB") == "1"


def integer(n, lo=0, hi=2**31 - 1):
    require(type(n) is int and lo <= n <= hi)
    return n


def identifier(x):
    require(type(x) is str and re.fullmatch("[a-f0-9]{32}", x))
    return x


def number(x):
    require(x is None or type(x) is str and re.fullmatch("0|[1-9][0-9]{0,29}", x))
    return int(x) if x is not None else None


def preferences(c, pid):
    row = rights.one(c, "SELECT * FROM w_consent WHERE pid=?", pid)
    return dict(
        rev=row["rev"] if row else 0, **{k: bool(row and row[k]) for k in FLAGS}
    )


def summary(row):
    d = dict(row)
    net = delta(d.pop("base"), d["balance"])
    elapsed = None if d["last_at"] is None else d["last_at"] - d["started"]
    hourly = ratio(net * 3600 if net is not None else None, elapsed)
    return dict(
        d,
        elapsed=elapsed,
        net=None if net is None else str(net),
        honey_hour=None if hourly is None else str(hourly),
    )


def owner(c, uid, op, d, now):
    if op == "latest" and "pids" in d:
        ids = d["pids"]
        require(set(d) == {"pids"} and type(ids) is list and 1 <= len(ids) <= 20)
        cards = []
        for pid in ids:
            try:
                request = dict(pid=pid, view="card", limit=1)
                page = owner(c, uid, op, request, now)
                cards.append(dict(page, prefs=preferences(c,pid)))
            except Error as error:
                if error.status not in (403,404):
                    raise
                cards.append(None)
        return dict(cards=cards)
    pid = d["pid"]
    if os.getenv("KK_MODE") == "telegram":
        require(permitted(c, uid, pid), 404, "private")
    require(
        type(pid) is str
        and rights.one(c, "SELECT 1 FROM profiles WHERE uid=? AND pid=?", uid, pid),
        403,
        "profile",
    )
    section = d["section"] if op == "export" else op
    fields = {"pid"}
    if op == "graph":
        fields.update(("hours","known"))
    elif op == "consent":
        fields.update(("rev", *FLAGS))
    elif op == "erase":
        fields.update(("rev", "password"))
    elif op != "preferences":
        fields.update(("limit", "cursor"))
        if op == "export":
            fields.update(("section", "password"))
        if section == "range":
            fields.update(("sid", "step", "from", "to"))
    if op == "latest" and "view" in d:
        require(d["view"] in ("card","overview"))
        fields.update(("view", "known"))
        if d["view"] == "overview":
            fields.add("previous")
    require(set(d) <= fields)
    old = preferences(c, pid)
    if op == "preferences":
        return old
    if op in ("consent", "erase"):
        require(integer(d["rev"]) == old["rev"], 409, "revision")
        if op == "erase":
            c.execute("DELETE FROM w_consent WHERE pid=?", (pid,))
            flags = dict.fromkeys(FLAGS, False)
        else:
            flags = {k: d[k] for k in FLAGS}
            require(all(type(v) is bool for v in flags.values()))
            require(
                flags["stats"]
                or not any(flags[k] for k in ("bag", "history", "inventory"))
            )
            for k in ("stats", "diagnostics"):
                if flags[k]:
                    rights.authorize(c, uid, pid, now, k)
            c.execute(
                "UPDATE w_session SET ended=? WHERE pid=? AND ended IS NULL", (now, pid)
            )
        c.execute(
            """INSERT INTO w_consent VALUES(?,?,?,?,?,?,?,?)
        ON CONFLICT(pid) DO UPDATE SET rev=excluded.rev,stats=excluded.stats,history=excluded.history,
        bag=excluded.bag,inventory=excluded.inventory,diagnostics=excluded.diagnostics""",
            (pid, uid, old["rev"] + 1, *flags.values()),
        )
        return preferences(c, pid)
    export = op == "export"
    if export:
        op = d["section"]
    else:
        rights.authorize(
            c, uid, pid, now, "diagnostics" if op == "reports" else "stats"
        )
    if op == "graph":
        result=graph.history(c, pid, old, now, d["hours"])
        return graph.compact(result,d["known"]) if "known" in d else result
    limit = integer(d.get("limit", 200), 1, 500)
    cursor = integer(d.get("cursor", 0), 0, 10000000)
    params = [pid, now]
    if op == "range":
        step = d["step"]
        require(step in ("raw", "hour"))
        table, span = ("w_point", P.detail) if step == "raw" else ("w_hour", P.hourly)
        a, b = integer(d["from"], 0, 2**40), integer(d["to"], 1, 2**40)
        require(0 < b - a <= span)
        sql = f"""SELECT x.* FROM {table} x JOIN w_session s USING(sid)
          WHERE s.pid=? AND x.expires>? AND s.expires>? AND x.sid=? AND x.at>=? AND x.at<? ORDER BY x.at"""
        params.extend([now, identifier(d["sid"]), a, b])
    elif op == "sessions-list":
        sql = """SELECT sid,started,last_rx,ended,last_at,base,balance,high FROM w_session
        WHERE pid=? AND expires>? AND history=1 ORDER BY started DESC,sid"""
    else:
        require(op in ("latest", "snapshots", "reports"))
        table = {
            "latest": "w_latest",
            "snapshots": "w_snapshot",
            "reports": "w_incident",
        }[op]
        sql = f"SELECT * FROM {table} WHERE pid=? AND expires>? ORDER BY at DESC,rowid"
    if op == "snapshots" and not export:
        sql = "SELECT * FROM w_snapshot WHERE pid=? AND expires>? AND kind IN ('inventory','collections') ORDER BY at DESC,rowid"
    rows = [
        dict(r)
        for r in c.execute(sql + " LIMIT ? OFFSET ?", (*params, limit + 1, cursor))
    ]
    if op == "sessions-list":
        rows = list(map(summary, rows))
    if op == "snapshots":
        for row in rows:
            row["items"] = json.loads(row["items"])
    if op == "latest" and rows:
        latest = rows[0]
        pollen, capacity = number(latest["pollen"]), number(latest["capacity"])
        latest["bag_percent"] = (
            None
            if pollen is None or not capacity
            else str(ratio(pollen * 100, capacity))
        )
        s = rights.one(
            c,
            "SELECT sid,started,last_rx,ended,last_at,base,balance,high FROM w_session WHERE sid=? AND pid=? AND expires>?",
            rows[0]["sid"],
            pid,
            now,
        )
        if s:
            session = summary(s)
            covered = rights.one(
                c,
                "SELECT sum(covered) FROM w_hour WHERE sid=? AND expires>?",
                s["sid"],
                now,
            )[0]
            coverage = ratio(covered, session["elapsed"])
            session["coverage"] = str(coverage) if coverage is not None else None
            latest["session"] = session
            latest["fresh"] = (
                s["ended"] is None and min(s["last_rx"], latest["at"]) > now - 90
            )
        if not export and "view" in d and not overview.project(c,uid,latest,old,d,now):
            rows = []
        if rows and "known" in d:
            require("previous" not in d)
            overview.compact(latest, old["rev"], d["known"])
    return dict(
        **({"prefs":old} if op=="latest" and "known" in d else {}),
        rows=rows[:limit],
        next_cursor=cursor + limit if len(rows) > limit else None,
        rev=old["rev"],
    )


def _before_boundary(c, sid, boundary):
    """Seconds in the earlier hour from the only edge straddling its end."""
    left = rights.one(c, """SELECT at,honey FROM w_point WHERE sid=? AND at>=? AND at<?
        ORDER BY at DESC LIMIT 1""", sid, boundary - 60, boundary)
    right = rights.one(c, """SELECT at,honey FROM w_point WHERE sid=? AND at>=? AND at<?
        ORDER BY at LIMIT 1""", sid, boundary, boundary + 60)
    if not left or not right:
        return 0
    markers=dict(c.execute("SELECT at,kind FROM w_marker WHERE sid=? AND at BETWEEN ? AND ?",(sid,left[0],right[0])).fetchall())
    if graph.split_edge(markers.get(left[0]),markers.get(right[0])):
        return 0
    return sum(boundary - a for a, _, _, _ in segments([tuple(left), tuple(right)], 60))


def aggregate(c, sid, h):
    # Include the next hour's first minute only for clipping a crossing segment.
    points = [
        (t, number(v))
        for t, v in c.execute(
            "SELECT at,honey FROM w_point WHERE sid=? AND at BETWEEN ? AND ? ORDER BY at",
            (sid, h - 60, h + 3659),
        )
    ]
    inside = [(t, v) for t, v in points if h <= t < h + 3600]
    known = [(t, v) for t, v in inside if v is not None]
    markers=dict(c.execute("SELECT at,kind FROM w_marker WHERE sid=? AND at BETWEEN ? AND ?",(sid,h-60,h+3659)).fetchall())
    covered = sum(
        max(0, min(h + 3600, b) - max(h, a)) for a, b, _, _ in segments(points, 60)
        if not markers or not graph.split_edge(markers.get(a), markers.get(b))
    )
    if not inside and not covered:
        return
    stats = [None] * 6
    if known:
        values = [v for _, v in known]
        stats = [
            known[0][0],
            known[-1][0],
            *map(str, (values[0], values[-1], min(values), max(values))),
        ]
    c.execute(
        "INSERT OR REPLACE INTO w_hour VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (sid, h, *stats, len(inside), len(known), covered, h + 3600 + P.hourly),
    )


def ingest(c, token, op, d, now, *, accepted=None):
    require(type(d) is dict and integer(d["schema"]) == 1)
    dev = rights.device(c, token, now)
    uid, pid, did = dev["uid"], dev["pid"], dev["did"]
    if os.getenv("KK_MODE") == "telegram":
        require(permitted(c, uid, pid), 404, "private")
    diag = op in ("incidents", "diagnostic-permissions")
    feature = "diagnostics" if diag else "stats"
    rights.authorize(c, uid, pid, now, feature)
    scope = rights.one(c, "SELECT * FROM w_scope WHERE did=?", did)
    require(scope and scope[feature], 403, "scope")
    prefs = preferences(c, pid)
    if op in ("permissions", "diagnostic-permissions"):
        require(set(d) == {"schema"})
        if diag:
            return dict(rev=prefs["rev"], diagnostics=prefs["diagnostics"])
        prefs.pop("diagnostics")
        return prefs
    require(prefs[feature], 403, "consent")
    common = {"schema", "rev"}
    if diag:
        require(
            set(d) == common | {"id", "reason"}
            and d["reason"] in ("disconnect", "kick", "unknown")
        )
        ident = identifier(d["id"])
        require(integer(d["rev"]) == prefs["rev"], 409, "revision")
        old = rights.one(
            c, "SELECT reason FROM w_incident WHERE pid=? AND id=?", pid, ident
        )
        if old:
            require(old[0] == d["reason"], 409, "conflict")
        else:
            require(
                rights.one(c, "SELECT count(*) FROM w_incident WHERE pid=?", pid)[0]
                < 256,
                429,
                "rate",
            )
            c.execute(
                "INSERT INTO w_incident VALUES(?,?,?,?,?)",
                (pid, ident, now, d["reason"], now + P.diagnostics),
            )
            if accepted is not None:
                # RAM-only provenance. A later reissue of the same device identity
                # is not authority to hand off a previously captured incident.
                accepted.append((
                    uid, pid, did, dev["generation"], dev["profile_rev"],
                    prefs["rev"], ident, now, now + P.diagnostics,
                ))
        return {"ok": True}
    if op == "sessions":
        require(
            set(d) == common | {"run", "history", "bag"}
            and type(d["history"]) is bool
            and type(d["bag"]) is bool
        )
        require(not d["history"] or prefs["history"], 403, "history")
        require(not d["bag"] or prefs["bag"], 403, "bag")
        run = identifier(d["run"])
        rev = integer(d["rev"])
        require(rev == prefs["rev"], 409, "revision")
        s = rights.one(c, "SELECT * FROM w_session WHERE did=? AND run=?", did, run)
        if s:
            require(
                s["rev"] == rev
                and s["history"] == d["history"]
                and s["bag"] == d["bag"]
                and s["ended"] is None
                and s["expires"] > now,
                409,
                "closed",
            )
            return dict(sid=s["sid"], rev=rev, started=s["started"])
        sid = secrets.token_hex(16)
        c.execute(
            "UPDATE w_session SET ended=? WHERE did=? AND ended IS NULL", (now, did)
        )
        c.execute(
            """INSERT INTO w_session(sid,pid,did,run,rev,history,bag,started,last_rx,expires)
          VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                sid,
                pid,
                did,
                run,
                rev,
                d["history"],
                d["bag"],
                now,
                now,
                now + (P.sessions if d["history"] else P.live),
            ),
        )
        return dict(sid=sid, rev=rev, started=now)
    sid = identifier(d["sid"])
    s = rights.one(
        c,
        "SELECT * FROM w_session WHERE pid=? AND did=? AND sid=? AND expires>?",
        pid,
        did,
        sid,
        now,
    )
    require(s, 403, "session")
    require(integer(d["rev"]) == s["rev"] == prefs["rev"], 409, "revision")
    if op == "end":
        require(set(d) == common | {"sid"} or
                (set(d)==common|{"sid","event"} and d["event"]=="manual_stop"))
        if "event" in d and s["history"] and s["last_at"] is not None:
            c.execute("""INSERT OR IGNORE INTO w_marker
                SELECT sid,at,'manual_stop' FROM w_point WHERE sid=? AND at=?""",
                (sid,s["last_at"]))
        c.execute(
            "UPDATE w_session SET ended=coalesce(ended,?) WHERE sid=?", (now, sid)
        )
        return {"ok": True}
    require(
        op == "batches" and set(d) - {"snapshot","native","sync"} == common | {"sid", "seq", "points"}
    )
    seq = integer(d["seq"], 1)
    digest = hashlib.sha256(
        json.dumps(d, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    prior = rights.one(
        c, "SELECT digest,expires FROM w_batch WHERE sid=? AND seq=?", sid, seq
    )
    if prior:
        require(prior[0] == digest and prior[1] > now, 409, "conflict")
        return dict(ack=seq, duplicate=True)
    require(
        s["ended"] is None and s["high"] - 120 < seq <= s["high"] + 120, 409, "sequence"
    )
    points = d["points"]
    require(type(points) is list and 1 <= len(points) <= 24)
    history = s["history"]
    ttl = P.detail if history else P.live
    last = -1
    hours = set()
    protected = {}
    for p in points:
        require(
            type(p) is dict
            and "t" in p
            and set(p) <= {"t", "honey", "pollen", "capacity", "event", "phase", "buffs"}
        )
        require(s["bag"] or not {"pollen", "capacity"}.intersection(p), 403, "bag")
        t = s["started"] + integer(p["t"])
        # Do not rebuild a partially expired hour from a truncated raw series.
        earliest = now - ttl + (3660 if history else 0)
        require(earliest < t <= now + 120 and t > last, 422, "time")
        if last >= 0:
            require(t - first <= 120)
        else:
            first = t
        last = t
        values = [p.get(k) for k in ("honey", "pollen", "capacity")]
        for v in values:
            number(v)
        if history:
            hour = t // 3600 * 3600
            offset = t - hour
            hours.add(hour)
            # Inserting a late point (including null) can create or split a
            # <=60s observed edge on either side of the UTC bucket boundary.
            if offset < 60:
                if hour - 3600 - 59 <= now - ttl:
                    # An entering edge at the PREVIOUS hour's start could have
                    # expired. Preserve its aggregate; only its ending edge can
                    # change. The intake cutoff rules out new points before this
                    # boundary in this batch, so this is the pre-batch value.
                    if hour not in protected:
                        protected[hour] = _before_boundary(c, sid, hour)
                else:
                    hours.add(hour - 3600)
            elif offset > 3600 - 60:
                hours.add(hour + 3600)
            c.execute(
                "INSERT INTO w_point VALUES(?,?,?,?,?,?)", (sid, t, *values, t + ttl)
            )
            if "phase" in p or "buffs" in p:
                levels=graph.attributes(p)
                c.execute("INSERT INTO w_activity VALUES(?,?,?,?)",(sid,t,p.get("phase"),levels))
            if "event" in p:
                require(p["event"] in graph.EVENTS)
                c.execute("INSERT INTO w_marker VALUES(?,?,?)",(sid,t,p["event"]))
        if t == s["started"]:
            c.execute("UPDATE w_session SET base=? WHERE sid=?", (values[0], sid))
    if not history:
        require(
            seq > s["high"] and (s["last_at"] is None or first > s["last_at"]),
            409,
            "stale",
        )
        c.execute("DELETE FROM w_batch WHERE sid=?", (sid,))
    if "sync" in d:
        require(history and prefs["inventory"] and not {"native","snapshot"}.intersection(d), 403, "inventory")
        payload = overview.reconstruct(c,pid,sid,s["started"],last,now,d["sync"])
        overview.store(c,pid,sid,last,payload,P.snapshots,allow_pollen=bool(s["bag"] and prefs["bag"]))
    if "native" in d:
        require(history and prefs["inventory"] and "snapshot" not in d, 403, "inventory")
        overview.store(c,pid,sid,last,d["native"],P.snapshots,allow_pollen=bool(s["bag"] and prefs["bag"]))
    if "snapshot" in d:
        require(prefs["inventory"] and history, 403, "inventory")
        snap = d["snapshot"]
        require(
            type(snap) is dict
            and set(snap) == {"kind", "items"}
            and snap["kind"] in ("inventory", "collections")
        )
        items = snap["items"]
        require(type(items) is dict and len(items) <= 128)
        for k, v in items.items():
            require(re.fullmatch("[1-9][0-9]{0,5}", k))
            require(snapshot_diff.quantity_ok(v))
        c.execute(
            """INSERT INTO w_snapshot VALUES(?,?,?,?,?,?) ON CONFLICT(pid,kind)
        DO UPDATE SET at=excluded.at,sid=excluded.sid,items=excluded.items,expires=excluded.expires
        WHERE excluded.at>w_snapshot.at""",
            (
                pid,
                snap["kind"],
                last,
                sid,
                json.dumps(items, sort_keys=True),
                last + P.snapshots,
            ),
        )
    for h in hours:
        aggregate(c, sid, h)
    for boundary, old in protected.items():
        change = _before_boundary(c, sid, boundary) - old
        if change:
            # Positive coverage requires a retained point in that previous hour,
            # whose own ingestion created the hourly row. No row synthesis.
            c.execute("UPDATE w_hour SET covered=covered+? WHERE sid=? AND at=?",
                      (change, sid, boundary - 3600))
    c.execute("INSERT INTO w_batch VALUES(?,?,?,?)", (sid, seq, digest, last + ttl))
    c.execute(
        """UPDATE w_session SET high=max(high,?),last_rx=?,expires=?,
    balance=CASE WHEN last_at IS NULL OR last_at<? THEN ? ELSE balance END,
    last_at=max(coalesce(last_at,0),?) WHERE sid=?""",
        (
            seq,
            now,
            now + (P.sessions if history else P.live),
            last,
            values[0],
            last,
            sid,
        ),
    )
    c.execute(
        """INSERT INTO w_latest VALUES(?,?,?,?,?,?,?) ON CONFLICT(pid) DO UPDATE SET
    sid=excluded.sid,at=excluded.at,honey=excluded.honey,pollen=excluded.pollen,
    capacity=excluded.capacity,expires=excluded.expires WHERE excluded.at>w_latest.at""",
        (pid, sid, last, *values, last + ttl),
    )
    return dict(ack=seq, duplicate=False)


def clean(db):
    index = getattr(db, "w26_receipts", None)
    if index is not None:
        index.prune(db.now())
    backlog = False
    for table in (
        "point",
        "batch",
        "hour",
        "incident",
        "snapshot",
        "latest",
        "session",
    ):
        with db.tx() as c:
            removed = c.execute(
                f"DELETE FROM w_{table} WHERE rowid IN (SELECT rowid FROM w_{table} WHERE expires<=? LIMIT ?)",
                (db.now(), P.portion),
            ).rowcount
            backlog |= removed == P.portion
    return backlog


def write(db, token, op, d):
    if op in ("batches", "sessions", "incidents"):
        require(shutil.disk_usage(db.path.parent).free > P.reserve, 503, "capacity")
    index = getattr(db, "w26_receipts", None) if op == "incidents" else None
    if index is not None:
        from .telegram_w26 import registry
        index = registry(db)
    accepted = [] if index is not None else None
    with db.tx() as c:
        result = ingest(c, token, op, d, db.now(), accepted=accepted)
    # No provenance before COMMIT or for an old idempotent retry.
    if accepted:
        from .telegram_w26 import after_commit
        for fields in accepted:
            try:
                after_commit(db,index,fields)
            except sqlite3.Error:
                # The incident itself committed. Fail closed on optional delivery eligibility,
                # not the authoritative receipt; an old duplicate must never mint provenance.
                logging.warning("Local incident delivery receipt unavailable")
    return result


async def maintenance(app):

    async def run():
        while True:
            try:
                if await asyncio.to_thread(clean, app[DATABASE]):
                    await asyncio.sleep(0.05)
                    continue
            except sqlite3.Error:
                logging.warning("W2 cleanup deferred")
            await asyncio.sleep(P.cleanup)

    task = asyncio.create_task(run())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
