"""One backend instance per private database. All decisions use fresh SQLite state."""

import hashlib
import hmac
import json
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .protocol import ALERTS, DEFAULT, PANELS, Error, require


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class Grant:
    owner: str
    profile: str
    chat: int
    device: str  # digest of dedicated S1 secret
    until: int
    channel: str = "local"

    @property
    def binding(self):
        return digest(f"{self.channel}/{self.chat}".encode())


def quiet(p, now):
    if p["quiet"] is None:
        return False
    a, b = p["quiet"]
    dt = datetime.fromtimestamp(now, ZoneInfo(p["tz"]))
    n = dt.hour * 60 + dt.minute
    return a <= n < b if a < b else n >= a or n < b


def validate(p):
    require(set(p) == set(DEFAULT) and p["lang"] in ("ru", "en"))
    require(all(type(p[k]) is bool for k in ("auto", "upload")))
    for k, options in [("alerts", ALERTS), ("visible", PANELS)]:
        require(
            type(p[k]) is list
            and len(set(p[k])) == len(p[k])
            and set(p[k]) <= set(options)
        )
    q = p["quiet"]
    require(
        q is None
        or (
            type(q) is list
            and len(q) == 2
            and all(type(t) is int and 0 <= t < 1440 for t in q)
            and q[0] != q[1]
        )
    )
    try:
        ZoneInfo(p["tz"])
    except (KeyError, ValueError, TypeError):
        raise Error(422, "timezone")


class Store:
    def __init__(self, path, grants, clock=time.time, limit=32):
        self.path = Path(path)
        self.clock = clock
        self.limit = limit
        self.grants = {g.profile: g for g in grants}
        require(
            len(self.grants)
            == len(grants)
            == len({g.chat for g in grants})
            == len({g.device for g in grants})
        )
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with closing(self.connect()) as c:
            require(c.execute("pragma user_version").fetchone()[0] in (0, 1))
            if grants:
                require(
                    not c.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='job_origin'"
                    ).fetchone(),
                    403,
                    "account_database",
                )
            c.execute("pragma journal_mode=WAL")
            c.executescript(Path(__file__).with_name("001.sql").read_text())
        with self.tx() as c:
            c.execute("UPDATE latest SET status='unknown' WHERE status='sending'")
            c.execute("DELETE FROM jobs WHERE state='sending'")
            c.execute("UPDATE jobs SET state='queued' WHERE state='render'")
            for g in grants:
                c.execute(
                    "INSERT OR IGNORE INTO pilot(profile,owner,binding,device,prefs) VALUES(?,?,?,?,?)",
                    (g.profile, g.owner, g.binding, g.device, json.dumps(DEFAULT)),
                )
                r = self.row(c, g.profile)
                require(
                    (r["owner"], r["binding"]) == (g.owner, g.binding),
                    403,
                    "binding_changed",
                )
                if r["device"] != g.device:
                    self.cancel(c, g.profile)
                    c.execute(
                        "UPDATE pilot SET device=?,enabled=1 WHERE profile=?",
                        (g.device, g.profile),
                    )
            self.clean(c)

    def connect(self):
        c = sqlite3.connect(self.path, timeout=3, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA secure_delete=ON")
        return c

    @contextmanager
    def tx(self):
        with closing(self.connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            with c:
                yield c

    def now(self):
        return int(self.clock())

    def row(self, c, pid):
        return c.execute("SELECT * FROM pilot WHERE profile=?", (pid,)).fetchone()

    def auth(self, c, g, device=True):
        r = self.row(c, g.profile)
        require(
            g == self.grants.get(g.profile)
            and self.now() < g.until
            and r
            and (r["owner"], r["binding"]) == (g.owner, g.binding),
            403,
            "denied",
        )
        require(
            not device or (r["enabled"] and r["device"] == g.device), 403, "revoked"
        )
        return r, json.loads(r["prefs"])

    def token(self, token):
        d = digest(token.encode())
        for g in self.grants.values():
            if hmac.compare_digest(d, g.device):
                with self.tx() as c:
                    self.auth(c, g)
                return g
        raise Error(401, "unauthorized")

    def info(self, g, device=False):
        with self.tx() as c:
            r, p = self.auth(c, g, device)
            return dict(
                rev=r["rev"],
                settings=p,
                enabled=bool(r["enabled"]),
                last_seen=r["last_seen"],
            )

    def latest(self, g):
        with self.tx() as c:
            _, p = self.auth(c, g, False)
            r = c.execute(
                "SELECT * FROM latest WHERE profile=?", (g.profile,)
            ).fetchone()
            if p["upload"] and r:
                return dict(
                    summary=json.loads(r["summary"]),
                    status=r["status"],
                    file_id=r["file_id"],
                )

    def cancel(self, c, pid):
        c.execute("DELETE FROM jobs WHERE profile=? AND state!='sending'", (pid,))
        c.execute(
            "UPDATE latest SET status='cancelled' WHERE profile=? AND status='queued'",
            (pid,),
        )

    def revoke(self, g):
        with self.tx() as c:
            self.auth(c, g, False)
            c.execute("UPDATE pilot SET enabled=0 WHERE profile=?", (g.profile,))
            self.cancel(c, g.profile)

    def update(self, g, rev, p):
        validate(p)
        with self.tx() as c:
            r, old = self.auth(c, g, False)
            require(rev == r["rev"], 409, "revision")
            self.cancel(c, g.profile)
            if not p["upload"]:
                c.execute("DELETE FROM latest WHERE profile=?", (g.profile,))
            if old["visible"] != p["visible"] or old["lang"] != p["lang"]:
                c.execute(
                    "UPDATE latest SET file_id=NULL WHERE profile=?", (g.profile,)
                )
            c.execute(
                "UPDATE pilot SET rev=rev+1,prefs=? WHERE profile=?",
                (json.dumps(p), g.profile),
            )

    def finish(self, c, j, status, file_id=None):
        if j["scene"] not in ALERTS:
            c.execute(
                "UPDATE latest SET status=?,file_id=? WHERE profile=? AND end=? AND status=?",
                (status, file_id, j["profile"], j["end"],
                 "sending" if j["state"] == "sending" else "queued"),
            )
        c.execute("DELETE FROM jobs WHERE id=?", (j["id"],))

    def clean(self, c):
        now = self.now()
        c.execute("DELETE FROM seen WHERE until<=?", (now,))
        for j in c.execute("SELECT * FROM jobs WHERE expires<=?", (now,)).fetchall():
            self.finish(c, j, "unknown" if j["state"] == "sending" else "expired")

    def accept(self, g, raw, decoded):
        scene, end, rev, s = decoded
        alert = scene in ALERTS
        event = f"{scene}-{end}"
        pid = g.profile
        with self.tx() as c:
            now = self.now()
            self.clean(c)
            r, p = self.auth(c, g)
            require(p["upload"], 403, "upload_disabled")
            seen = c.execute(
                "SELECT digest FROM seen WHERE profile=? AND event=?", (pid, event)
            ).fetchone()
            if seen:
                require(seen[0] == digest(raw), 409, "conflict")
                return "duplicate"
            require(rev == r["rev"], 409, "revision")
            require(now - (300 if alert else 7200) <= end <= now + 60, 409, "time")
            if alert:
                require(
                    not c.execute(
                        "SELECT 1 FROM seen WHERE profile=? AND event LIKE ? AND until>?",
                        (pid, scene + "-%", now + 86400 - 60),
                    ).fetchone(),
                    429,
                    "cooldown",
                )
                require(scene in p["alerts"], 403, "alert_disabled")
            else:
                last = c.execute(
                    "SELECT end FROM latest WHERE profile=?", (pid,)
                ).fetchone()
                require(not last or s["start"] >= last[0], 409, "stale_window")
                c.execute(
                    "DELETE FROM jobs WHERE profile=? AND scene NOT IN ('bag_full','planter_ready') AND state!='sending'",
                    (pid,),
                )
            queued = (alert or p["auto"]) and self.can_deliver(g) and not quiet(p, now)
            if queued:
                require(
                    c.execute("SELECT count(*) FROM jobs").fetchone()[0] < self.limit
                    and c.execute(
                        "SELECT count(*) FROM jobs WHERE profile=?", (pid,)
                    ).fetchone()[0]
                    < 2,
                    503,
                    "busy",
                )
                if alert:
                    require(
                        c.execute(
                            "SELECT count(*) FROM jobs WHERE scene IN ('bag_full','planter_ready')"
                        ).fetchone()[0]
                        < 8,
                        503,
                        "alerts_busy",
                    )
                c.execute(
                    "INSERT INTO jobs(profile,scene,end,rev,state,due,expires) VALUES(?,?,?,?,'queued',?,?)",
                    (pid, scene, end, rev, now, now + (300 if alert else 1800)),
                )
                self.bind_job(c, g)
            status = "queued" if queued else "suppressed"
            if not alert:
                c.execute(
                    "INSERT OR REPLACE INTO latest VALUES(?,?,?,?,NULL)",
                    (pid, end, json.dumps(s), status),
                )
            c.execute(
                "INSERT INTO seen VALUES(?,?,?,?)",
                (pid, event, digest(raw), now + 86400),
            )
            c.execute("UPDATE pilot SET last_seen=? WHERE profile=?", (now, pid))
            return status

    def can_deliver(self, g):
        return True

    def bind_job(self, c, g):
        """S1 grants are static. Account mode pins each job to its own device."""

    def job_grant(self, c, j):
        return self.grants.get(j["profile"])

    def check_job(self, c, j):
        g = self.job_grant(c, j)
        require(g is not None, 403)
        r, p = self.auth(c, g)
        require(p["upload"] and j["rev"] == r["rev"] and not quiet(p, self.now()), 403)
        if j["scene"] in ALERTS:
            require(j["scene"] in p["alerts"], 403)
            return g, p, None
        row = c.execute(
            "SELECT summary FROM latest WHERE profile=? AND end=?",
            (g.profile, j["end"]),
        ).fetchone()
        require(p["auto"] and row, 403)
        return g, p, json.loads(row[0])

    def take(self, job_id=None):
        with self.tx() as c:
            self.clean(c)
            if job_id is None:
                j = c.execute(
                    "SELECT * FROM jobs WHERE state='queued' AND due<=? ORDER BY due,id LIMIT 1",
                    (self.now(),),
                ).fetchone()
            else:
                j = c.execute(
                    "SELECT * FROM jobs WHERE state='render' AND id=?", (job_id,)
                ).fetchone()
            if not j:
                return
            try:
                g, p, s = self.check_job(c, j)
            except Error:
                self.finish(c, j, "cancelled")
                return
            if job_id is None:
                c.execute("UPDATE jobs SET state='render' WHERE id=?", (j["id"],))
            else:
                c.execute(
                    "UPDATE jobs SET state='sending',attempt=attempt+1 WHERE id=?",
                    (job_id,),
                )
                if s:
                    c.execute(
                        "UPDATE latest SET status='sending' WHERE profile=?",
                        (g.profile,),
                    )
            return dict(j), g, p, s

    def complete(self, i, status, file_id=None, delay=0):
        with self.tx() as c:
            j = c.execute(
                "SELECT * FROM jobs WHERE id=? AND state='sending'", (i,)
            ).fetchone()
            if not j:
                return
            if delay and j["attempt"] < 3:
                try:
                    self.check_job(c, j)
                except Error:
                    self.finish(c, j, "cancelled")
                    return
                c.execute(
                    "UPDATE jobs SET state='queued',due=? WHERE id=?",
                    (self.now() + delay, i),
                )
                if j["scene"] not in ALERTS:
                    c.execute(
                        "UPDATE latest SET status='queued' WHERE profile=? AND end=?",
                        (j["profile"], j["end"]),
                    )
            else:
                if self.row(c, j["profile"])["rev"] != j["rev"]:
                    file_id = None
                self.finish(c, j, status, file_id)

    def abort(self, i):
        with self.tx() as c:
            j = c.execute(
                "SELECT * FROM jobs WHERE id=? AND state='render'", (i,)
            ).fetchone()
            if j:
                self.finish(c, j, "failed")

    def block(self, g, i):
        with self.tx() as c:
            j = c.execute("SELECT * FROM jobs WHERE id=?", (i,)).fetchone()
            if j:
                self.finish(c, j, "failed")
            self.cancel(c, g.profile)
            p = json.loads(self.row(c, g.profile)["prefs"])
            p.update(auto=False, alerts=[])
            c.execute(
                "UPDATE pilot SET rev=rev+1,prefs=? WHERE profile=?",
                (json.dumps(p), g.profile),
            )

    def health(self):
        with closing(self.connect()) as c:
            c.execute("SELECT profile FROM pilot LIMIT 1").fetchone()
