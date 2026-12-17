"""Transactional local schedule/outbox and errors; no external provider."""

import asyncio
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiogram.exceptions import TelegramRetryAfter, TelegramForbiddenError
from aiogram.methods import SendMessage
from kk import telemetry
from kk.account_backup import backup, restore
from kk.account_stats import AccountStats
from kk.protocol import Error, DEFAULT
from kk.pipeline import Local
from kk.telegram_w2_schedule import Scheduler, one_due, recover, settings, _transition
from kk_classic.preview import Result
from tests.test_telemetry import NOW, seed, opening, batch, token, prefs
from tests.test_telegram_w2 import Capture


class Schedule(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        env = patch.dict(
            os.environ, {"KK_MODE": "local", "KK_W2_LAB": "1", "KK_W25_REPORTS": "1"}
        )
        env.start()
        self.addCleanup(env.stop)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.directory = Path(t.name)
        self.now = NOW
        self.db = AccountStats(
            self.directory / "lab", clock=lambda: self.now, w25_lab=True
        )
        seed(self.db, 2)
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO identities VALUES('u0','telegram','101',?)", (self.now,)
            )
            c.execute(
                "INSERT INTO identities VALUES('u1','telegram','202',?)", (self.now,)
            )
        self.sink = Capture()
        self.worker = Scheduler(self.db, self.sink)
        self.st = settings(
            self.db, 101, "p0", hours=1, rev=0, consent_rev=1, update_id=10
        )
        self.now = self.st["next_at"] - 60
        self.sid = telemetry.write(self.db, token(0), "sessions", opening())["sid"]
        self.now += 60
        telemetry.write(
            self.db, token(0), "batches", batch(self.sid, 1, (0, "12"), (60, "0"))
        )

    def state(self):
        return settings(self.db, 101, "p0")["last"]

    async def test_dispatch_schedule_settings_for_private_chat(self):
        from aiogram import Bot
        from aiogram.types import Update
        from unittest.mock import Mock, AsyncMock
        from kk.account_bot import dispatcher

        accounts = Mock(db=self.db, origin="https://karta.invalid")
        accounts.bot.return_value = dict(
            state="active", display="Test", lang="en", kkid=1000, role="user"
        )
        bot = Bot("100:placeholder")
        bot.session = AsyncMock()
        dp = dispatcher(accounts, self.sink)

        async def feed(route, i, chat=101):
            q = {
                "id": "local",
                "from": {"id": 101, "is_bot": False, "first_name": "Demo"},
                "message": {
                    "chat": {"id": chat, "type": "private"},
                    "message_id": 1,
                    "date": 1,
                },
                "chat_instance": "test",
                "data": "a:" + route,
            }
            await dp.feed_update(
                bot, Update.model_validate({"update_id": i, "callback_query": q})
            )

        await feed("w2p:p0", 410)
        self.assertIn("W2.5 / Local delivery", str(bot.session.call_args))
        await feed("w2h:p0:3:1:1", 411, chat=102)
        self.assertEqual(settings(self.db, 101, "p0")["hours"], 1)
        await feed("w2h:p0:3:1:1", 412)
        self.assertEqual(settings(self.db, 101, "p0")["hours"], 3)
        await feed("w2h:p0:0:1:1", 413)  # stale UI
        self.assertEqual(settings(self.db, 101, "p0")["hours"], 3)
        await feed("w2h:p0:0:2:1", 414)
        self.assertEqual(settings(self.db, 101, "p0")["hours"], 0)

    async def test_readonly_presentation_and_local_delivery_continuity(self):
        from io import BytesIO
        from PIL import Image
        from kk import account_stats
        from kk.account_bot import w25_status
        from kk_classic.render import LAYOUT

        def pilot(db):
            with db.tx() as c:
                row = c.execute(
                    "SELECT rev,prefs FROM pilot WHERE profile='p0'"
                ).fetchone()
                return tuple(row) if row else None

        # Reading the new screen didn't silently switch on S1 or create pilot prefs.
        self.assertIsNone(pilot(self.db))
        read = settings(self.db, 101, "p0")
        self.assertEqual(read["presentation"]["lang"], "ru")
        self.assertIsNone(pilot(self.db))
        # Deliberate change through the existing account preference service.
        with self.db.tx() as c:
            account_stats.configure(
                c,
                "u0",
                "p0",
                self.now,
                upload=False,
                auto=False,
                visible=["bag"],
                lang="en",
                quiet=[1397, 276],
                tz="Europe/Prague",
            )
        old = pilot(self.db)
        reopen = AccountStats(self.db.path, clock=lambda: self.now, w25_lab=True)
        status = settings(reopen, 101, "p0")
        en = w25_status(status, lambda _, en: en)
        ru = w25_status(status, lambda ru, _: ru)
        self.assertIn("Caption language: English", en)
        self.assertIn("Optional panels: Backpack", en)
        self.assertIn("23:17–04:36 Europe/Prague", en)
        self.assertIn("Язык подписи: English", ru)
        self.assertIn("Доп. панели: Рюкзак", ru)
        sink = Capture()
        self.assertTrue(await Scheduler(reopen, sink).step())
        result = sink.items[0][1]
        self.assertIn("Balance change", result.caption)
        self.assertNotIn("🎟", result.caption)
        with Image.open(BytesIO(result.png)) as im:
            # Hidden nested cards reveal the side panel, not canvas background.
            for w in LAYOUT["widgets"]:
                if w["type"] in (
                    "gradient",
                    "tracks",
                    "planter_card",
                    "events_card",
                    "session_card",
                ):
                    self.assertEqual(
                        len(
                            im.crop(
                                (
                                    w["x"] + 8,
                                    w["y"] + 8,
                                    w["x"] + w["w"] - 8,
                                    w["y"] + 36,
                                )
                            ).getcolors(100000)
                        )
                        > 1,
                        w["type"] == "gradient",
                        w["type"],
                    )
        st = settings(reopen, 101, "p0")
        self.assertIn("PNG accepted locally", w25_status(st, lambda _, en: en))
        self.assertEqual(pilot(reopen), old)
        # Reopening an existing database preserves both status and opts; a restore
        # keeps presentation only: no enrollment, no replay, original stays intact.
        dest, copy = (
            self.directory / "opts.bak",
            self.directory / "opts-restored.sqlite",
        )
        backup(reopen.path, dest)
        restore(dest, copy)
        restored = AccountStats(copy, clock=lambda: self.now, w25_lab=True)
        st_copy = settings(restored, 101, "p0")
        self.assertEqual((st_copy["hours"], st_copy["last"]), (0, None))
        self.assertEqual(st_copy["presentation"], st["presentation"])
        self.assertEqual(settings(reopen, 101, "p0")["last"], st["last"])
        self.assertEqual(pilot(restored), old)
        self.assertFalse(await Scheduler(restored, Capture()).step())

    async def test_render_lane_shared_across_paths_same_bytes_and_thread(self):
        import threading
        from kk.telegram_w2 import ManualReports, build, close_render_lane

        observed = []

        def measured(*data):
            observed.append(threading.current_thread())
            return build(*data)

        await Scheduler(self.db, self.sink, measured).step()
        await ManualReports(self.db, self.sink, measured).send(101, "p0", 1, 60)
        first, second = [x[1] for x in self.sink.items]
        self.assertEqual((first.png, first.caption), (second.png, second.caption))
        self.assertTrue(first.png.startswith(b"\x89PNG"))
        self.assertIs(observed[0], observed[1])
        self.assertTrue(observed[0].name.startswith("kk-local-w25-png"))
        await close_render_lane(self.db)
        self.assertFalse(observed[0].is_alive())

    async def test_render_lane_drains_offloop_cancels_waiter_and_reopens_cleanly(self):
        import contextvars
        import threading
        from kk.telegram_w2 import _prepare_local, close_render_lane

        entered, resume, queued_ran = (
            threading.Event(),
            threading.Event(),
            threading.Event(),
        )
        marker = contextvars.ContextVar("marker")
        marker.set("local request")

        def running():
            entered.set()
            if not resume.wait(5):
                raise AssertionError("slow fixture not released")
            return threading.current_thread(), marker.get()

        active = asyncio.create_task(_prepare_local(self.db, running))
        self.assertTrue(await asyncio.to_thread(entered.wait, 2))
        queued = asyncio.create_task(_prepare_local(self.db, queued_ran.set))
        await asyncio.sleep(0)  # submit the second item
        closing = asyncio.create_task(close_render_lane(self.db))
        try:
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(queued, 2)
            self.assertFalse(queued_ran.is_set())
            self.assertFalse(closing.done())
            with self.assertRaisesRegex(Error, "render_lane_closed"):
                await _prepare_local(self.db, queued_ran.set)
            another = asyncio.create_task(close_render_lane(self.db))
            await asyncio.sleep(0)
            self.assertFalse(another.done())
            closing.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await closing
        finally:
            resume.set()
            await asyncio.wait_for(close_render_lane(self.db), 2)
        await another
        old, request_marker = await active
        self.assertEqual(request_marker, "local request")
        self.assertFalse(old.is_alive())
        await close_render_lane(self.db)  # idempotent after shutdown
        fresh = AccountStats(self.db.path, clock=lambda: self.now, w25_lab=True)
        other = await _prepare_local(fresh, threading.current_thread)
        self.assertIsNot(old, other)
        await close_render_lane(fresh)
        self.assertFalse(other.is_alive())

    async def test_reopen_after_missed_slot_skips_fresh_data_then_runs_next_slot(self):
        def fresh(run):
            sid = telemetry.write(self.db, token(0), "sessions", opening(i=run))["sid"]
            self.now += 60
            telemetry.write(
                self.db, token(0), "batches", batch(sid, 1, (0, "12"), (60, "0"))
            )

        original_due = self.st["next_at"]
        self.now = original_due + 86400 + 36 * 60
        fresh(99)
        self.db = AccountStats(self.db.path, clock=lambda: self.now, w25_lab=True)
        recover(self.db)
        worker = Scheduler(self.db, self.sink)
        self.assertTrue(await worker.step())
        self.assertEqual(self.sink.count, 0)
        st = settings(self.db, 101, "p0")
        self.assertIsNone(st["last"])
        self.assertGreater(st["next_at"], self.now)
        self.assertFalse(await worker.step())
        self.now = st["next_at"] - 60
        fresh(100)
        self.assertTrue(await worker.step())
        self.assertEqual(self.sink.count, 1)

    async def test_retry_after_does_not_extend_original_slot_deadline(self):
        from kk.telegram_w2_schedule import SLOT_TTL

        class Later(Local):
            calls = 0

            async def send(sn, chat, result):
                sn.calls += 1
                raise TelegramRetryAfter(
                    method=SendMessage(chat_id=101, text="synthetic"),
                    message="fixture retry",
                    retry_after=10,
                )

        receiver = Later()
        deadline = self.st["next_at"] + SLOT_TTL
        self.now = deadline - 5
        worker = Scheduler(self.db, receiver, lambda *_: Result("fixture", None))
        self.assertTrue(await worker.step())
        with self.db.tx() as c:
            row = c.execute("SELECT slot,expires,state FROM w25_job").fetchone()
        self.assertEqual(tuple(row), (self.st["next_at"], deadline, "failed"))
        self.now = deadline + 5
        await worker.step()
        self.assertEqual(receiver.calls, 1)

    async def test_full_queue_preserves_nominal_slot_and_skips_it_on_expiry(self):
        from kk.telegram_w2_schedule import SLOT_TTL

        clock = [NOW]
        db = AccountStats(
            self.directory / "capacity", clock=lambda: clock[0], w25_lab=True
        )
        seed(db, 33)
        with db.tx() as c:
            c.executemany(
                "INSERT INTO identities VALUES(?,'telegram',?,?)",
                [(f"u{i}", str(2000 + i), NOW) for i in range(33)],
            )
        ids = []
        for i in range(33):
            settings(
                db, 2000 + i, f"p{i}", hours=1, rev=0, consent_rev=1, update_id=1000 + i
            )
            ids.append(telemetry.write(db, token(i), "sessions", opening(i))["sid"])
        clock[0] += 60
        slot = clock[0]
        for i, sid in enumerate(ids):
            telemetry.write(
                db, token(i), "batches", batch(sid, 1, (0, "12"), (60, "0"))
            )
        with db.tx() as c:
            c.execute("UPDATE w25_schedule SET next_at=?", (slot,))
        for _ in range(32):
            self.assertTrue(one_due(db))
        with db.tx() as c:
            stalled = c.execute(
                "SELECT pid FROM w25_schedule WHERE next_at=?", (slot,)
            ).fetchone()[0]
            self.assertEqual(
                c.execute(
                    "SELECT count(*) FROM w25_job WHERE state='queued'"
                ).fetchone()[0],
                32,
            )
        clock[0] += 30
        self.assertFalse(one_due(db))
        with db.tx() as c:
            self.assertEqual(
                c.execute(
                    "SELECT next_at FROM w25_schedule WHERE pid=?", (stalled,)
                ).fetchone()[0],
                slot,
            )
        clock[0] = slot + SLOT_TTL
        self.assertTrue(one_due(db))
        with db.tx() as c:
            self.assertGreater(
                c.execute(
                    "SELECT next_at FROM w25_schedule WHERE pid=?", (stalled,)
                ).fetchone()[0],
                clock[0],
            )
            self.assertIsNone(
                c.execute("SELECT 1 FROM w25_job WHERE pid=?", (stalled,)).fetchone()
            )

    async def test_real_partial_png_and_dedup_without_fresh_observations(self):
        await self.worker.step()
        self.assertEqual(self.state()["state"], "sent")
        self.assertTrue(self.sink.items[0][1].png.startswith(b"\x89PNG"))
        self.assertEqual(self.sink.items[0][0], 101)
        self.assertFalse(await self.worker.step())
        self.now = settings(self.db, 101, "p0")["next_at"]
        self.assertTrue(await self.worker.step())
        self.assertEqual(self.sink.count, 1)

    async def test_quiet_and_empty_are_not_fixtures(self):
        import json

        with self.db.tx() as c:
            hh = (self.now // 60) % 1440
            c.execute(
                "INSERT INTO pilot(profile,owner,binding,device,prefs) VALUES('p0','u0','','',?)",
                (json.dumps(dict(DEFAULT, quiet=[hh, (hh + 60) % 1440])),),
            )
        self.assertTrue(await self.worker.step())
        self.assertIsNone(self.state())
        self.assertEqual(self.sink.count, 0)
        settings(self.db, 202, "p1", hours=1, rev=0, consent_rev=1, update_id=15)
        self.now = settings(self.db, 202, "p1")["next_at"]
        for _ in range(3):
            await self.worker.step()
        self.assertIsNone(settings(self.db, 202, "p1")["last"])
        self.assertEqual(self.sink.count, 0)

    async def test_stop_binding_rights_and_restart(self):
        self.assertTrue(one_due(self.db))
        with self.assertRaises(Error):
            settings(self.db, 202, "p0", hours=0, rev=1, consent_rev=1, update_id=11)
        with self.assertRaisesRegex(Error, "revision"):
            settings(self.db, 101, "p0", hours=0, rev=0, consent_rev=1, update_id=12)
        j, _ = _transition(self.db)
        self.assertEqual(self.state()["state"], "render")
        recover(self.db)
        self.assertEqual(self.state()["state"], "queued")
        _transition(self.db)
        _transition(self.db, j)
        recover(self.db)
        self.assertEqual(self.state()["state"], "unknown")
        self.assertFalse(await self.worker.step())
        self.assertEqual(self.sink.count, 0)
        settings(self.db, 101, "p0", hours=0, rev=1, consent_rev=1, update_id=13)
        self.assertIsNone(self.state())
        with self.db.tx() as c:
            c.execute("DELETE FROM identities WHERE uid='u0' AND kind='telegram'")
            self.assertEqual(
                c.execute("SELECT count(*) FROM w25_schedule").fetchone()[0], 0
            )

    async def test_cancel_during_render_and_do_not_reenable_after_consent_changes(self):
        def stop(*args):
            with self.db.tx() as c:
                telemetry.owner(
                    c, "u0", "consent", prefs(rev=1, history=False), self.now
                )
            return Result("synthetic", None)

        service = Scheduler(self.db, self.sink, stop)
        self.assertTrue(await service.step())
        with self.db.tx() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM w25_schedule").fetchone()[0], 0
            )
            self.assertEqual(c.execute("SELECT count(*) FROM w25_job").fetchone()[0], 0)
            telemetry.owner(c, "u0", "consent", prefs(rev=2, history=True), self.now)
        self.assertEqual(settings(self.db, 101, "p0")["hours"], 0)
        self.assertEqual(self.sink.count, 0)

    async def test_rate_limit_retry_and_ambiguous_never_replayed(self):
        class Flaky(Local):
            calls = 0

            async def send(sn, chat, result):
                sn.calls += 1
                if sn.calls == 1:
                    raise TelegramRetryAfter(
                        method=SendMessage(chat_id=101, text="synthetic"),
                        message="retry",
                        retry_after=5,
                    )
                raise TimeoutError("synthetic lost result")

        flaky = Flaky()
        w = Scheduler(self.db, flaky, lambda *args: Result("synthetic", None))
        await w.step()
        self.assertEqual(self.state()["state"], "queued")
        self.now += 4
        self.assertFalse(await w.step())
        self.now += 1
        self.assertTrue(await w.step())
        self.assertEqual(self.state()["state"], "unknown")
        recover(self.db)
        self.assertFalse(await w.step())
        self.assertEqual(flaky.calls, 2)

    async def test_restore_manifest_and_owner_erase(self):
        self.assertTrue(one_due(self.db))
        dest = self.directory / "backup.sqlite"
        info = backup(self.db.path, dest)
        self.assertEqual(info["schema_versions"][-1], 8)
        self.assertEqual(info["tables"]["w25_job"], 1)
        restored = restore(dest, self.directory / "restored.sqlite")
        self.assertEqual(restored["tables"]["w25_job"], 0)
        self.assertEqual(restored["tables"]["w25_schedule"], 0)
        # Our source DB was not modified by restoration.
        self.assertEqual(self.state()["state"], "queued")
        with self.db.tx() as c:
            telemetry.owner(
                c, "u0", "erase", {"pid": "p0", "rev": 1, "password": "test"}, self.now
            )
            self.assertEqual(
                c.execute("SELECT count(*) FROM w25_schedule").fetchone()[0], 0
            )
            self.assertEqual(c.execute("SELECT count(*) FROM w25_job").fetchone()[0], 0)

    async def test_known_forbidden_disables_only_the_current_schedule(self):
        class Refuses(Local):
            async def send(sn, chat, result):
                raise TelegramForbiddenError(
                    method=SendMessage(chat_id=101, text="synthetic"),
                    message="forbidden",
                )

        await Scheduler(
            self.db, Refuses(), lambda *args: Result("fixture", None)
        ).step()
        st = settings(self.db, 101, "p0")
        self.assertEqual((st["hours"], st["last"]["state"]), (0, "failed"))

    async def test_migration_008_rolls_back_without_altering_w2(self):
        from kk.accounts import migrate

        # Reconstruct the v007 starting point only inside this temporary DB.
        with self.db.tx() as c:
            triggers = [
                r[0]
                for r in c.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger' AND name GLOB 'w25_*'"
                )
            ]
            for t in triggers:
                c.execute(f'DROP TRIGGER "{t}"')
            c.execute("DROP TABLE w25_job")
            c.execute("DROP TABLE w25_schedule")
            c.execute("DELETE FROM schema_versions WHERE v=8")
        orig = Path.read_text

        def damaged(path, *args, **kwargs):
            s = orig(path, *args, **kwargs)
            return s + "\nINVALID SQL;" if path.name == "008.sql" else s

        with patch.object(Path, "read_text", damaged):
            with self.assertRaises(sqlite3.DatabaseError):
                migrate(self.db, w25_lab=True)
        with self.db.tx() as c:
            self.assertIsNone(
                c.execute("SELECT 1 FROM sqlite_master WHERE name='w25_job'").fetchone()
            )
            self.assertEqual(c.execute("SELECT COUNT(*) FROM w_point").fetchone()[0], 2)
        migrate(self.db, w25_lab=True)
        self.assertEqual(settings(self.db, 101, "p0")["hours"], 0)

    async def test_default_and_restore_compatibility(self):
        from kk.__main__ import w25_schema
        from kk.accounts import migrate
        from kk.account_backup import verify

        # Even with flags in this test's environment, a generic AccountStats/CLI
        # caller has not explicitly opted this database into the lab schema.
        db = AccountStats(self.directory / "standard")
        with db.tx() as c:
            self.assertEqual(
                list(
                    r[0] for r in c.execute("SELECT v FROM schema_versions ORDER BY v")
                ),
                list(range(2, 8)),
            )
            self.assertIsNone(
                c.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='w25_schedule'"
                ).fetchone()
            )
        plain = backup(db.path, self.directory / "standard-backup")
        self.assertEqual(plain["schema_versions"], list(range(2, 8)))
        self.assertEqual(
            restore(self.directory / "standard-backup", self.directory / "from-007")[
                "schema_versions"
            ],
            list(range(2, 8)),
        )
        base = {"KK_MODE": "local", "KK_W2_LAB": "1", "KK_W25_REPORTS": "1"}
        self.assertTrue(w25_schema(base, "local"))
        for env, mode in [
            ({}, "local"),
            (base | {"KK_W25_REPORTS": "0"}, "local"),
            (base | {"KK_W2_LAB": "0"}, "local"),
            (base, "telegram"),
            (base | {"BOT_TOKEN": "synthetic"}, "local"),
        ]:
            self.assertFalse(w25_schema(env, mode))
        migrate(db, w25_lab=True)
        self.assertEqual(verify(db.path)["schema_versions"][-1], 8)
        # Disabling the feature leaves data/schema intact, but no scheduler starts.
        migrate(db)
        with db.tx() as c:
            c.execute("UPDATE schema_versions SET checksum='damaged' WHERE v=8")
        with self.assertRaisesRegex(Error, "schema_checksum"):
            migrate(db)

    async def test_no_default_schedules(self):
        # Paired profile and S1 preferences alone are not authorization for this path.
        self.assertEqual(settings(self.db, 202, "p1")["hours"], 0)
        before = self.now
        st = settings(self.db, 101, "p0", hours=6, rev=1, consent_rev=1, update_id=33)
        self.assertTrue(before < st["next_at"] <= before + 6 * 3600)
        with patch.dict(os.environ, {"KK_MODE": "telegram"}):
            with self.assertRaisesRegex(Error, "lab_disabled"):
                await self.worker.step()


if __name__ == "__main__":
    unittest.main()
