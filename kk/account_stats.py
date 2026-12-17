"""KK Account adapter for S1. Pilot rows store preferences only, never authority."""

import json
import os
import time

from . import rights
from .protocol import DEFAULT, require
from .storage import Grant, Store, digest, validate

# Job identity is immutable. A revoked device cancels only its own pending sends.
# A job already dispatched cannot be recalled. Do not retry it after revocation.


def _chat(c, uid):
    row = c.execute(
        "SELECT value FROM identities WHERE uid=? AND kind='telegram' AND verified>0",
        (uid,),
    ).fetchone()
    return int(row[0]) if row else 0


def _prefs(c, uid, pid, now, *, initialize=True):
    rights.authorize(c, uid, pid, now, feature="stats")
    user = c.execute("SELECT lang,tz,state FROM users WHERE uid=?", (uid,)).fetchone()
    require(user and user["state"] == "active", 403, "denied")
    defaults = dict(DEFAULT, lang=user["lang"], tz=user["tz"])
    if initialize:
        c.execute(
            "INSERT OR IGNORE INTO pilot(profile,owner,binding,device,prefs) VALUES(?,?,'','',?)",
            (pid, uid, json.dumps(defaults)),
        )
    row = c.execute("SELECT * FROM pilot WHERE profile=?", (pid,)).fetchone()
    if row is None and not initialize:
        return None, defaults
    require(row and row["owner"] == uid, 403, "denied")
    return row, json.loads(row["prefs"])


def snapshot(c, uid, pid, now):
    row, prefs = _prefs(c, uid, pid, now)
    last = (
        c.execute(
            "SELECT summary,status FROM latest WHERE profile=?", (pid,)
        ).fetchone()
        if prefs["upload"]
        else None
    )
    return dict(
        **prefs,
        rev=row["rev"],
        last_seen=row["last_seen"],
        summary=json.loads(last["summary"]) if last else None,
        status=last["status"] if last else None,
    )


def _save(c, pid, prefs):
    c.execute("DELETE FROM jobs WHERE profile=? AND state!='sending'", (pid,))
    c.execute("UPDATE latest SET file_id=NULL WHERE profile=?", (pid,))
    c.execute(
        "UPDATE pilot SET prefs=?,rev=rev+1 WHERE profile=?", (json.dumps(prefs), pid)
    )


def configure(c, uid, pid, now, upload, auto, rev=None, **prefs):
    row, old = _prefs(c, uid, pid, now)
    require(rev is None or rev == row["rev"], 409, "revision")
    new = dict(old, upload=upload, auto=auto, **prefs)
    if not upload:
        new["alerts"] = []
    validate(new)
    require(
        not (auto or new["alerts"]) or (upload and _chat(c, uid)),
        409,
        "telegram_required",
    )
    _save(c, pid, new)
    if not upload:
        c.execute("DELETE FROM latest WHERE profile=?", (pid,))
    return snapshot(c, uid, pid, now)


def unlink(c, uid):
    for row in c.execute(
        "SELECT profile,prefs FROM pilot WHERE owner=?", (uid,)
    ).fetchall():
        _save(c, row["profile"], dict(json.loads(row["prefs"]), auto=False, alerts=[]))


def erase(c, uid):
    for table in ("jobs", "seen", "latest"):
        c.execute(
            f"DELETE FROM {table} WHERE profile IN (SELECT profile FROM pilot WHERE owner=?)",
            (uid,),
        )
    c.execute("DELETE FROM pilot WHERE owner=?", (uid,))


def import_pilot(c, uid, pid, now, source_pid):
    """Call only after explicit owner confirmation in a BEGIN IMMEDIATE transaction.

    Move preferences and the latest synthetic summary, never a grant or file_id.
    Require a previously unused target and a positive verified chat binding.
    """
    target, _ = _prefs(c, uid, pid, now)
    chat = _chat(c, uid)
    channel = os.getenv("KK_BOT_USERNAME", "KKarta_app").lower().lstrip("@")
    require(chat > 0 and channel == "kkarta_app", 403, "denied")
    source = c.execute(
        """SELECT * FROM pilot WHERE profile=? AND binding=?
        AND NOT EXISTS(SELECT 1 FROM profiles WHERE pid=?)""",
        (source_pid, digest(f"{channel}/{chat}".encode()), source_pid),
    ).fetchone()
    require(source, 403, "denied")
    require(
        target["rev"] == 1
        and target["last_seen"] is None
        and not c.execute("SELECT 1 FROM latest WHERE profile=?", (pid,)).fetchone(),
        409,
        "target_not_empty",
    )
    prefs = json.loads(source["prefs"])
    validate(prefs)
    _save(c, pid, prefs)
    c.execute(
        "UPDATE pilot SET last_seen=? WHERE profile=?", (source["last_seen"], pid)
    )
    c.execute("DELETE FROM jobs WHERE profile=?", (source_pid,))
    c.execute("DELETE FROM seen WHERE profile=?", (source_pid,))
    c.execute(
        "UPDATE latest SET profile=?,file_id=NULL WHERE profile=?", (pid, source_pid)
    )
    c.execute("DELETE FROM pilot WHERE profile=?", (source_pid,))
    return snapshot(c, uid, pid, now)


class AccountStats(Store):
    def __init__(self, path, clock=time.time, limit=32, *, w25_lab=False):
        from .accounts import migrate

        super().__init__(path, [], clock, limit)
        migrate(self, w25_lab=w25_lab)

    def clean(self, c):
        super().clean(c)
        # Store.__init__ performs recovery before the first account migration.
        if not c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='job_origin'"
        ).fetchone():
            return
        c.execute(
            """DELETE FROM jobs WHERE state!='sending' AND id IN (
              SELECT o.job FROM job_origin o
              LEFT JOIN devices d ON d.did=o.did
              LEFT JOIN licenses l ON l.uid=d.uid
              LEFT JOIN profiles p ON p.uid=d.uid AND p.pid=d.pid
              WHERE d.did IS NULL OR d.expires<=? OR l.uid IS NULL OR l.ends<=?
              OR l.status!='active' OR d.generation!=l.generation
              OR p.pid IS NULL OR d.profile_rev!=p.rev)""",
            (self.now(), self.now()),
        )

    def _grant(self, c, d):
        require(d and self.now() < d["expires"], 401, "unauthorized")
        require(
            c.execute(
                """SELECT 1 FROM profiles p JOIN licenses l USING(uid)
               WHERE p.uid=? AND p.pid=? AND p.rev=? AND l.generation=?""",
                (d["uid"], d["pid"], d["profile_rev"], d["generation"]),
            ).fetchone(),
            401,
            "revoked",
        )
        return Grant(
            d["uid"], d["pid"], _chat(c, d["uid"]), d["did"], d["expires"], "account"
        )

    def token(self, token):
        with self.tx() as c:
            grant = self._grant(c, rights.device(c, token, self.now()))
            self.auth(c, grant)
            return grant

    def auth(self, c, g, device=True):
        current = self._grant(
            c, c.execute("SELECT * FROM devices WHERE did=?", (g.device,)).fetchone()
        )
        require(current == g, 403, "revoked")
        return _prefs(c, g.owner, g.profile, self.now())

    def can_deliver(self, g):
        return g.chat > 0

    def bind_job(self, c, g):
        c.execute(
            "INSERT INTO job_origin VALUES(last_insert_rowid(),?,?)",
            (g.device, g.binding),
        )

    def job_grant(self, c, j):
        d = c.execute(
            """SELECT d.*, o.binding FROM job_origin o JOIN devices d ON d.did=o.did
               WHERE o.job=? AND d.pid=?""",
            (j["id"], j["profile"]),
        ).fetchone()
        g = self._grant(c, d)
        require(g.chat and g.binding == d["binding"], 403, "recipient_changed")
        return g
