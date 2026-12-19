"""W2.6 local manual JSON handoff for newly accepted, source-verified incidents."""

import asyncio
import json
import os
import secrets
import threading
from collections import OrderedDict
from dataclasses import dataclass

from . import rights, telemetry
from .pipeline import Local, Telegram
from .protocol import Error, require

FILENAME = "KK-Disconnect.json"
MEDIA = "application/json"


def enabled():
    return (os.getenv("KK_MODE") == "local" or telemetry.delivery_pilot()) and telemetry.enabled() and os.getenv("KK_W26_REPORTS") == "1"


@dataclass(frozen=True)
class Receipt:
    uid: str
    pid: str
    did: str
    license_generation: int
    profile_revision: int
    revision: int
    incident: str
    received: int
    expires: int


class Receipts:
    """Bounded, process-local provenance only. No raw incident text or chat address."""

    def __init__(self, limit=1024):
        self.items = OrderedDict()
        self.lock = threading.Lock()
        self.limit = limit

    def prune(self, now):
        with self.lock:
            for k, r in list(self.items.items()):
                if r.expires <= now:
                    del self.items[k]

    def forget(self, pid):
        with self.lock:
            for k, r in list(self.items.items()):
                if r.pid == pid:
                    del self.items[k]

    def accept(self, fields):
        item = Receipt(*fields)
        with self.lock:
            profile_keys = [k for k, r in self.items.items() if r.pid == item.pid]
            if len(profile_keys) >= 32:
                del self.items[profile_keys[0]]
            if len(self.items) >= self.limit:
                self.items.popitem(last=False)
            key = secrets.token_urlsafe(12)
            while key in self.items:
                key = secrets.token_urlsafe(12)
            self.items[key] = item

    def candidates(self, pid, now):
        self.prune(now)
        with self.lock:
            return [(k, r) for k, r in reversed(self.items.items()) if r.pid == pid]

    def consume(self, key, expected):
        """At most one attempt per incident, including two distinct button updates."""
        with self.lock:
            require(self.items.get(key) is expected, 409, "receipt_consumed")
            del self.items[key]

    def resolve(self, key, now):
        self.prune(now)
        with self.lock:
            return self.items.get(key)


def install(db, *, local_diagnostics=False):
    """Explicit local bootstrap; no database migration or backfill."""
    require(type(local_diagnostics) is bool)
    if local_diagnostics:
        require(enabled(), 403, "lab_disabled")
        db.w26_receipts = Receipts()


def after_commit(db, index, fields):
    """Serialize promotion against a concurrent owner consent/erase transaction."""
    receipt = Receipt(*fields)
    with db.tx() as c:
        now = db.now()
        prefs = telemetry.preferences(c, receipt.pid)
        if (
            prefs["diagnostics"]
            and prefs["rev"] == receipt.revision
            and rights.one(
                c,
                "SELECT 1 FROM w_incident WHERE pid=? AND id=? AND at=? AND expires>?",
                receipt.pid,
                receipt.incident,
                receipt.received,
                now,
            )
        ):
            index.accept(fields)


def registry(db):
    value = getattr(db, "w26_receipts", None)
    return value if enabled() and isinstance(value, Receipts) else None


def _gate(c, chat, pid, now):
    require(type(chat) is int and chat > 0 and type(pid) is str and 0 < len(pid) <= 64)
    ident = rights.one(
        c,
        "SELECT uid,verified FROM identities WHERE kind='telegram' AND value=? AND verified>0",
        str(chat),
    )
    require(ident, 403, "binding")
    uid = ident["uid"]
    if telemetry.delivery_pilot():
        require(telemetry.permitted(c, uid, pid), 403, "private")
    rights.authorize(c, uid, pid, now, "diagnostics")
    prefs = telemetry.preferences(c, pid)
    require(prefs["diagnostics"], 403, "consent")
    # Independent from Statistics, History, W2.5 schedules and S1 upload flags.
    return uid, prefs["rev"], ident["verified"]


def _eligible(c, receipt, gate, now):
    uid, rev, _ = gate
    if receipt.uid != uid or receipt.revision != rev or receipt.expires <= now:
        return None
    row = rights.one(
        c,
        """SELECT i.at,i.reason FROM w_incident i
        JOIN devices d ON d.did=? AND d.uid=? AND d.pid=i.pid AND d.expires>?
           AND d.generation=? AND d.profile_rev=?
        JOIN w_scope sc ON sc.did=d.did AND sc.diagnostics=1
        JOIN profiles p ON p.pid=d.pid AND p.uid=d.uid AND d.profile_rev=p.rev
        JOIN licenses l ON l.uid=p.uid AND l.generation=d.generation
        WHERE i.pid=? AND i.id=? AND i.at=? AND i.expires>?""",
        receipt.did,
        uid,
        now,
        receipt.license_generation,
        receipt.profile_revision,
        receipt.pid,
        receipt.incident,
        receipt.received,
        now,
    )
    if not row or row["reason"] not in ("disconnect", "kick", "unknown"):
        return None
    return dict(
        schema="kk.diagnostics.receipt/1", reason=row["reason"], received_at=row["at"]
    )


def latest(db, chat, pid):
    index = registry(db)
    require(index is not None, 404, "lab_disabled")
    with db.tx() as c:
        now = db.now()
        gate = _gate(c, chat, pid, now)
        for ref, rec in index.candidates(pid, now):
            summary = _eligible(c, rec, gate, now)
            if summary:
                return dict(
                    ref=ref,
                    reason=summary["reason"],
                    received_at=summary["received_at"],
                )
    return None


def _claim(db, chat, ref, *, update_id=None, prior=None):
    index = registry(db)
    require(index is not None, 404, "lab_disabled")
    require(type(ref) is str and len(ref) == 16, 404, "no_receipt")
    with db.tx() as c:
        now = db.now()
        if prior is not None:
            require(prior[3] is index, 409, "source_changed")
            rec = prior[2]
        else:
            rec = index.resolve(ref, now)
            require(rec, 404, "no_receipt")
        gate = _gate(c, chat, rec.pid, now)
        payload = _eligible(c, rec, gate, now)
        require(payload, 404, "no_receipt")
        if prior is not None:
            require((gate, payload) == prior[:2], 409, "changed")
        else:
            require(type(update_id) is int and update_id >= 0)
            require(
                c.execute(
                    "INSERT OR IGNORE INTO processed_updates VALUES(?,?)",
                    (update_id, now),
                ).rowcount,
                409,
                "duplicate",
            )
            index.consume(ref, rec)
        return gate, payload, rec, index


def render(payload):
    # Allowlist from typed fields: never serialise a raw DB row, username, chat ID, token,
    # client-provided incident ID, server name, log line, arbitrary JSON, or path.
    return (
        json.dumps(
            {k: payload[k] for k in ("schema", "reason", "received_at")},
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


class Documents:
    def __init__(self, db, transport, formatter=render):
        self.db, self.transport, self.formatter = db, transport, formatter
        self.lock = asyncio.Lock()

    async def send(self, chat, ref, update_id):
        require(enabled() and isinstance(self.transport, Telegram if telemetry.delivery_pilot() else Local), 404, "lab_disabled")
        require(not self.lock.locked(), 429, "busy")
        async with self.lock:
            snapshot = await asyncio.to_thread(
                _claim, self.db, chat, ref, update_id=update_id
            )
            data = await asyncio.to_thread(self.formatter, snapshot[1])
            await asyncio.to_thread(_claim, self.db, chat, ref, prior=snapshot)
            if isinstance(self.transport,Telegram):
                with self.db.tx() as c:
                    ru=rights.one(c,"SELECT lang FROM users WHERE uid=?",snapshot[2].uid)[0]=="ru"
                caption=("Диагностика подключения. В JSON указано время получения. Причина не подтверждена."
                         if ru else "Connection diagnostics. JSON shows receipt time. Cause unconfirmed.")
                return await self.transport.document(chat,FILENAME,MEDIA,data,caption=caption)
            return await self.transport.document(chat, FILENAME, MEDIA, data)
