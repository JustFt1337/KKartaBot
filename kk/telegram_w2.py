"""W2.5 manual Classic reports. Opt-in lab; never opens a Telegram connection."""

import asyncio
import os
import time

from kk_classic.preview import Result
from kk_classic.presentation import caption
from kk_classic.render import LAYOUT, render

from . import account_stats, rights, telemetry
from .pipeline import Local
from .protocol import PANELS, require
from .telemetry_classic import window


def enabled():
    return telemetry.enabled() and os.getenv("KK_W25_REPORTS") == "1"


def _snapshot(db, chat, pid, pref_rev, *, claim=None, expected=None):
    """Read one bounded snapshot. Recheck authorization without fetching points after render."""
    require(enabled(), 404, "lab_disabled")
    require(type(chat) is int and chat > 0 and type(pid) is str and 0 < len(pid) <= 64)
    with db.tx() as c:
        now = db.now()
        user = rights.one(c, "SELECT uid FROM identities WHERE kind='telegram' AND value=? AND verified>0", str(chat))
        require(user, 403, "binding")
        uid = user["uid"]
        # _prefs checks the profile owner, active account and license before returning existing presentation prefs.
        row, prefs = account_stats._prefs(c, uid, pid, now)
        require(row["rev"] == pref_rev, 409, "presentation_changed")
        consent = telemetry.preferences(c, pid)
        require(consent["stats"] and consent["history"], 403, "consent")
        # No client-supplied chat, session, or device ID. Do not select history from
        # an old revision, a revoked device, a different owner or an expired detail window.
        session = rights.one(c, """
            SELECT s.* FROM w_session s
            JOIN devices d ON d.did=s.did AND d.pid=s.pid
            JOIN w_scope sc ON sc.did=d.did AND sc.stats=1
            JOIN profiles p ON p.pid=d.pid AND p.uid=d.uid AND p.rev=d.profile_rev
            JOIN licenses l ON l.uid=p.uid AND l.generation=d.generation
            WHERE s.pid=? AND p.uid=? AND s.rev=? AND s.history=1
              AND d.expires>? AND s.expires>? AND s.last_at>s.started
              AND s.last_at>? AND s.last_at<=?
            ORDER BY s.started DESC,s.sid DESC LIMIT 1
        """, pid, uid, consent["rev"], now, now, now - telemetry.P.detail, now)
        require(session, 404, "no_history")
        end = session["last_at"]
        start = max(session["started"], end - 3600)
        # New samples during render are harmless; the selected window is immutable.
        identity = (uid, pid, session["sid"], session["did"], consent["rev"], pref_rev)
        if expected is not None:
            prior, valid_until = expected
            require(identity == prior and now < valid_until, 409, "source_changed")
            return
        rows = [dict(r) for r in c.execute("""
            SELECT sid,at,honey,pollen,capacity,expires FROM w_point
            WHERE sid=? AND at BETWEEN ? AND ? AND expires>? ORDER BY at LIMIT 3601
        """, (session["sid"], start, end, now))]
        require(rows and rows[-1]["at"] == end, 404, "no_history")
        require(type(claim) is int and claim >= 0)
        require(c.execute("INSERT OR IGNORE INTO processed_updates VALUES(?,?)", (claim, now)).rowcount, 409, "duplicate")
        return (identity, min(r["expires"] for r in rows)), rows, dict(session), start, end, prefs


def build(rows, session, start, end, prefs):
    model = window(rows, session, start, end)
    visible = set(prefs["visible"])
    hide = {widget for key, widget in PANELS.items() if key not in visible}
    layout = dict(LAYOUT, widgets=[w for w in LAYOUT["widgets"] if w["type"] not in hide])
    # This route is strictly a local lab. Keep Classic's synthetic/partial labels.
    message = "\n".join(line for line in caption(model, prefs["lang"]).splitlines()
                       if "stats" in visible or not line.startswith("🎟"))
    try:
        png = render(model, layout)
    except (OSError, RuntimeError, ValueError):
        png = None
    return Result(message, png)


class ManualReports:
    """One bounded render per dispatcher, shared cooldown; no network retries or stored image."""

    def __init__(self, db, transport, renderer=build):
        self.db = db
        self.transport = transport
        self.renderer = renderer
        self.pending = None
        self.next_at = 0.0

    async def send(self, chat, pid, rev, update_id):
        # Even a misconfigured caller cannot select the Telegram transport in the lab.
        require(enabled() and isinstance(self.transport, Local), 404, "lab_disabled")
        require(self.pending is None or self.pending.done(), 429, "busy")
        require(time.monotonic() >= self.next_at, 429, "cooldown")
        abandoned = asyncio.Event()
        self.pending = asyncio.create_task(self._run(chat, pid, rev, update_id, abandoned))
        # If the caller disappears, don't dispatch the result. Uncancelled background
        # rendering stays bounded by this task, which still owns the render slot.
        try:
            return await asyncio.shield(self.pending)
        except asyncio.CancelledError:
            abandoned.set()
            raise

    async def _run(self, chat, pid, rev, update_id, abandoned):
        identity, *data = await asyncio.to_thread(_snapshot, self.db, chat, pid, rev, claim=update_id)
        self.next_at = time.monotonic() + 10
        result = await asyncio.to_thread(self.renderer, *data)
        await asyncio.to_thread(_snapshot, self.db, chat, pid, rev, expected=identity)
        if not abandoned.is_set():
            return await self.transport.send(chat, result)

