"""Private W2.5 hourly delivery lab. The outbox stores no reports, tokens or chat IDs."""

import asyncio
import hashlib
import logging
from contextlib import suppress

from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)

from . import account_stats, rights, telemetry
from .pipeline import Local, Telegram
from .protocol import Error, require
from .storage import quiet
from .telegram_w2 import (
    _lane_open,
    _prepare_local,
    _snapshot,
    _source,
    build,
    close_render_lane,
    enabled,
)


# The existing 30-minute delivery budget starts at the nominal schedule slot,
# never at a later restart, queue drain, or retry.
SLOT_TTL = 30 * 60


def _binding(c, chat, pid, now):
    require(type(chat) is int and chat > 0 and type(pid) is str and 0 < len(pid) <= 64)
    row = rights.one(
        c,
        """SELECT i.uid,i.verified,p.rev FROM identities i
        JOIN profiles p ON p.uid=i.uid WHERE i.kind='telegram' AND i.value=?
        AND i.verified>0 AND p.pid=?""",
        str(chat),
        pid,
    )
    require(row, 403, "binding")
    uid = row["uid"]
    if telemetry.delivery_pilot():
        require(telemetry.permitted(c,uid,pid),403,"private")
    license = rights.authorize(c, uid, pid, now, "stats")
    # Digest ties enrollment to this verified identity; it is not an authentication credential.
    binding = hashlib.sha256(f"{uid}:{chat}:{row['verified']}".encode()).hexdigest()
    consent = telemetry.preferences(c, pid)
    require(consent["stats"] and consent["history"], 403, "consent")
    return (uid, binding, consent["rev"], license["generation"], row["rev"])


def _next(pid, hours, now):
    period = hours * 3600
    jitter = int.from_bytes(hashlib.sha256(pid.encode()).digest()[:2], "big") % 120
    return ((now - jitter) // period + 1) * period + jitter


def settings(db, chat, pid, *, hours=None, rev=None, consent_rev=None, update_id=None):
    """Authenticated owner callback only. Existing S1 auto settings do not opt in."""
    require(enabled(), 404, "lab_disabled")
    with db.tx() as c:
        now = db.now()
        uid, binding, consent, generation, profile_rev = _binding(c, chat, pid, now)
        old = rights.one(c, "SELECT * FROM w25_schedule WHERE pid=?", pid)
        old_rev = old["rev"] if old else 0
        if hours is not None:
            require(type(hours) is int and hours in (0, 1, 3, 6))
            require(
                type(rev) is int and rev == old_rev and consent_rev == consent,
                409,
                "revision",
            )
            require(type(update_id) is int and update_id >= 0)
            require(
                c.execute(
                    "INSERT OR IGNORE INTO processed_updates VALUES(?,?)",
                    (update_id, now),
                ).rowcount,
                409,
                "duplicate",
            )
            c.execute("DELETE FROM w25_job WHERE pid=?", (pid,))
            c.execute(
                """INSERT INTO w25_schedule
                (pid,uid,binding,consent_rev,license_gen,profile_rev,rev,hours,next_at)
                VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(pid) DO UPDATE SET
                uid=excluded.uid,binding=excluded.binding,consent_rev=excluded.consent_rev,
                license_gen=excluded.license_gen,profile_rev=excluded.profile_rev,
                rev=excluded.rev,hours=excluded.hours,next_at=excluded.next_at""",
                (
                    pid,
                    uid,
                    binding,
                    consent,
                    generation,
                    profile_rev,
                    old_rev + 1,
                    hours,
                    _next(pid, hours, now) if hours else 0,
                ),
            )
            old = rights.one(c, "SELECT * FROM w25_schedule WHERE pid=?", pid)
        job = rights.one(
            c, "SELECT state,end_at FROM w25_job WHERE pid=? AND expires>?", pid, now
        )
        # A settings view or interval change must not initialize or mutate S1.
        _, prefs = account_stats._prefs(c, uid, pid, now, initialize=False)
        return {
            "presentation": {k: prefs[k] for k in ("lang", "visible", "quiet", "tz")},
            "rev": old["rev"] if old else 0,
            "consent_rev": consent,
            "hours": old["hours"] if old else 0,
            "next_at": old["next_at"] if old else 0,
            "last": dict(job) if job else None,
        }


def _current(c, schedule, now):
    require(enabled() and schedule and schedule["hours"] > 0, 403, "disabled")
    ident = rights.one(
        c,
        "SELECT value FROM identities WHERE kind='telegram' AND uid=? AND verified>0",
        schedule["uid"],
    )
    require(ident and ident[0].isdecimal() and len(ident[0]) <= 20, 403, "binding")
    chat = int(ident[0])
    require(
        _binding(c, chat, schedule["pid"], now)
        == tuple(
            schedule[k]
            for k in ("uid", "binding", "consent_rev", "license_gen", "profile_rev")
        ),
        403,
        "binding_changed",
    )
    return chat


def one_due(db):
    """Enqueue at most one profile. No backlog replay; at most 32 active jobs (1/profile)."""
    require(enabled(), 404, "lab_disabled")
    with db.tx() as c:
        now = db.now()
        # Expired payloads never exist on disk; terminal metadata lasts at most one day.
        c.execute(
            "UPDATE w25_job SET state='expired' WHERE expires<=? AND state IN ('queued','render')",
            (now,),
        )
        c.execute("DELETE FROM w25_job WHERE expires<?", (now - 86400,))
        sub = rights.one(
            c,
            "SELECT * FROM w25_schedule WHERE hours>0 AND next_at<=? ORDER BY next_at,pid LIMIT 1",
            now,
        )
        if not sub:
            return False
        pid = sub["pid"]
        deadline = sub["next_at"] + SLOT_TTL
        if (
            now < deadline
            and rights.one(
                c,
                "SELECT count(*) FROM w25_job WHERE state IN ('queued','render','sending')",
            )[0]
            >= 32
        ):
            # Preserve the original deadline. The caller still drains one ready
            # job, or sleeps on idle; pressure must not revive an overdue slot.
            return False
        c.execute(
            "UPDATE w25_schedule SET next_at=? WHERE pid=?",
            (_next(pid, sub["hours"], now), pid),
        )
        try:
            chat = _current(c, sub, now)
        except Error:
            c.execute("DELETE FROM w25_schedule WHERE pid=?", (pid,))
            return True
        if now >= deadline:
            return True  # Never backfill an expired slot with freshly arrived data.
        try:
            ident, session, _, end, prefs = _source(c, chat, pid, now)
        except Error:
            return True  # No eligible current session. Never substitute canned S1 data.
        if (
            quiet(prefs, now)
            or end < now - 3600
            or (session["sid"], end) == (sub["last_sid"], sub["last_end"])
        ):
            return True
        busy = rights.one(c, "SELECT state FROM w25_job WHERE pid=?", pid)
        if busy and busy[0] in ("queued", "render", "sending"):
            return True
        c.execute(
            """INSERT OR REPLACE INTO w25_job
            (pid,slot,schedule_rev,pref_rev,sid,end_at,due,expires,state)
            VALUES(?,?,?,?,?,?,?,?,'queued')""",
            (
                pid,
                sub["next_at"],
                sub["rev"],
                ident[-1],
                session["sid"],
                end,
                now,
                deadline,
            ),
        )
        c.execute(
            "UPDATE w25_schedule SET last_sid=?, last_end=? WHERE pid=?",
            (session["sid"], end, pid),
        )
        return True


def recover(db):
    require(enabled(), 404, "lab_disabled")
    # The standalone process already owns the exclusive account DB runtime lock.
    with db.tx() as c:
        c.execute("UPDATE w25_job SET state='queued' WHERE state='render'")
        c.execute("UPDATE w25_job SET state='unknown' WHERE state='sending'")


def _guard(c, job, now):
    require(job["expires"] > now, 409, "expired")
    sub = rights.one(c, "SELECT * FROM w25_schedule WHERE pid=?", job["pid"])
    require(sub and job["schedule_rev"] == sub["rev"], 409, "schedule_changed")
    chat = _current(c, sub, now)
    _, _, _, _, prefs = _source(
        c, chat, job["pid"], now, job["pref_rev"], (job["sid"], job["end_at"])
    )
    require(not quiet(prefs, now), 403, "quiet")
    return chat


def _transition(db, work=None, valid_until=None):
    with db.tx() as c:
        now = db.now()
        if work is None:
            j = rights.one(
                c,
                "SELECT * FROM w25_job WHERE state='queued' AND due<=? ORDER BY due,pid LIMIT 1",
                now,
            )
        else:
            j = rights.one(
                c,
                """SELECT * FROM w25_job WHERE pid=? AND slot=? AND schedule_rev=?
                     AND state='render'""",
                work["pid"],
                work["slot"],
                work["schedule_rev"],
            )
        if not j:
            return None
        try:
            chat = _guard(c, j, now)
            require(valid_until is None or now < valid_until, 409, "expired_points")
        except Error:
            c.execute("UPDATE w25_job SET state='cancelled' WHERE pid=?", (j["pid"],))
            return None
        if work is None:
            c.execute("UPDATE w25_job SET state='render' WHERE pid=?", (j["pid"],))
        else:
            c.execute(
                "UPDATE w25_job SET state='sending',attempt=attempt+1 WHERE pid=?",
                (j["pid"],),
            )
        return dict(j), chat


def _finish(db, job, expected, state, delay=0):
    with db.tx() as c:
        now = db.now()
        j = rights.one(
            c,
            "SELECT * FROM w25_job WHERE pid=? AND slot=? AND schedule_rev=? AND state=?",
            job["pid"],
            job["slot"],
            job["schedule_rev"],
            expected,
        )
        if not j:
            return
        if delay and j["attempt"] < 3 and now + delay < j["expires"]:
            state = "queued"
        c.execute(
            "UPDATE w25_job SET state=?,due=? WHERE pid=?",
            (state, now + delay, j["pid"]),
        )


def _forbidden(db, job):
    # Disable only this exact subscription after a confirmed provider refusal.
    # An old send must never alter a newly configured schedule.
    with db.tx() as c:
        changed = c.execute(
            "UPDATE w25_job SET state='failed' WHERE pid=? AND slot=? AND schedule_rev=? AND state='sending'",
            (job["pid"], job["slot"], job["schedule_rev"]),
        ).rowcount
        if changed:
            c.execute(
                "UPDATE w25_schedule SET hours=0,next_at=0,rev=rev+1 WHERE pid=? AND rev=?",
                (job["pid"], job["schedule_rev"]),
            )


class Scheduler:
    def __init__(self, db, transport, renderer=build):
        require(enabled() and isinstance(transport, Telegram if telemetry.delivery_pilot() else Local), 404, "lab_disabled")
        self.db, self.transport, self.renderer = db, transport, renderer
        self.lock = asyncio.Lock()

    async def step(self):
        async with self.lock:
            planned = await asyncio.to_thread(one_due, self.db)
            work = await asyncio.to_thread(_transition, self.db)
            if not work:
                return planned
            job, chat = work
            args = (self.db, chat, job["pid"], job["pref_rev"])
            pin = (job["sid"], job["end_at"])
            try:
                identity, *data = await asyncio.to_thread(_snapshot, *args, pinned=pin)
                result = await _prepare_local(self.db, self.renderer, *data)
                await asyncio.to_thread(_snapshot, *args, pinned=pin, expected=identity)
            except Error:
                await asyncio.to_thread(_finish, self.db, job, "render", "cancelled")
                return True
            except Exception:
                await asyncio.to_thread(_finish, self.db, job, "render", "failed")
                return True
            if not await asyncio.to_thread(_transition, self.db, job, identity[1]):
                return True
            if not _lane_open(self.db):
                await asyncio.to_thread(_finish, self.db, job, "sending", "cancelled")
                return True
            delay = 0
            try:
                await asyncio.wait_for(self.transport.send(chat, result), 40)
                state = "sent" if result.png else "text"
            except TelegramRetryAfter as exc:
                delay = max(1, int(exc.retry_after))
                state = "failed"
            except TelegramForbiddenError:
                await asyncio.to_thread(_forbidden, self.db, job)
                return True
            except TelegramBadRequest:
                state = "failed"
            except Exception:
                # The outcome of a timeout/lost response is not a confirmed failure.
                state = "unknown"
            await asyncio.to_thread(_finish, self.db, job, "sending", state, delay)
            return True

    async def run(self):
        await asyncio.to_thread(recover, self.db)
        while True:
            try:
                if not await self.step():
                    await asyncio.sleep(10)
            except Exception:
                logging.error("W2.5 local reporting worker unavailable")
                await asyncio.sleep(10)


def install(app, db, transport):
    if not enabled() or not isinstance(transport, Telegram if telemetry.delivery_pilot() else Local):
        return

    async def background(_app):
        task = asyncio.create_task(Scheduler(db, transport).run())
        try:
            yield
        finally:
            task.cancel()
            try:
                with suppress(asyncio.CancelledError):
                    await task
            finally:
                await close_render_lane(db)

    app.cleanup_ctx.append(background)
