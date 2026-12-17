"""Synthetic W2 -> Classic -> local delivery. All DBs temporary. No Telegram requests."""

import asyncio
import os
import tempfile
import threading
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from aiogram import Bot
from aiogram.types import Update
from PIL import Image

from kk import telemetry
from kk.account_bot import dispatcher
from kk.account_stats import AccountStats
from kk.pipeline import Local
from kk.protocol import Error
from kk.telegram_w2 import ManualReports, build
from tests.test_telemetry import NOW, batch, opening, prefs, seed, token


class Capture(Local):
    def __init__(self):
        super().__init__()
        self.items = []

    async def send(self, chat, result):
        self.items.append((chat, result))
        return await super().send(chat, result)


class ManualClassic(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        env = patch.dict(
            os.environ, {"KK_MODE": "local", "KK_W2_LAB": "1", "KK_W25_REPORTS": "1"}
        )
        env.start()
        self.addCleanup(env.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.now = NOW
        self.db = AccountStats(Path(temp.name) / "lab", clock=lambda: self.now)
        seed(self.db, 2)
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO identities VALUES('u0','telegram','101',?)", (self.now,)
            )
            c.execute(
                "INSERT INTO identities VALUES('u1','telegram','202',?)", (self.now,)
            )
            c.execute("UPDATE users SET lang='en' WHERE uid='u0'")
        sid = telemetry.write(self.db, token(0), "sessions", opening())["sid"]
        self.now += 20
        telemetry.write(
            self.db, token(0), "batches", batch(sid, 1, (0, "4"), (20, "0"))
        )
        self.local = Capture()
        self.report = ManualReports(self.db, self.local)

    async def test_dispatch_from_private_profile(self):
        accounts = Mock(db=self.db)
        dp = dispatcher(accounts, self.local)
        bot = Bot("100:placeholder")
        bot.session = AsyncMock()

        async def feed(chat, kind, i):
            q = {
                "id": "test",
                "from": {"id": 101, "is_bot": False, "first_name": "Test"},
                "message": {
                    "chat": {"id": chat, "type": kind},
                    "message_id": 1,
                    "date": 1,
                },
                "chat_instance": "test",
                "data": "a:w25:p0:1",
            }
            await dp.feed_update(
                bot, Update.model_validate({"update_id": i, "callback_query": q})
            )

        await feed(-5, "group", 1)
        await feed(102, "private", 2)
        self.assertEqual(self.local.count, 0)
        await feed(101, "private", 3)
        self.assertEqual(self.local.count, 1)
        chat, result = self.local.items[0]
        self.assertEqual(chat, 101)
        # Captions use observed W2 points, not S1 canned fixtures, and preserve measured zero.
        self.assertIn("Balance change   -4", result.caption.replace("−", "-"))
        self.assertIn("Balance   0", result.caption)
        self.assertIn("partial window", result.caption)
        with Image.open(BytesIO(result.png)) as im:
            self.assertEqual((im.format, im.size), ("PNG", (2048, 1979)))
            im.verify()

    async def test_rights_flags_and_wrong_recipient(self):
        for chat, pid in [(101, "p1"), (202, "p0"), (999, "p0")]:
            with self.assertRaises(Error):
                await self.report.send(chat, pid, 1, 7)
        with self.assertRaises(Error):
            await self.report.send(101, "p0", 2, 7)
        with patch.dict(os.environ, {"KK_MODE": "telegram"}):
            with self.assertRaises(Error):
                await self.report.send(101, "p0", 1, 7)
        with patch.dict(os.environ, {"KK_W25_REPORTS": "0"}):
            with self.assertRaises(Error):
                await self.report.send(101, "p0", 1, 7)
        with self.assertRaises(Error):
            await ManualReports(self.db, AsyncMock()).send(101, "p0", 1, 7)
        with self.db.tx() as c:
            telemetry.owner(c, "u0", "consent", prefs(rev=1, history=False), self.now)
        with self.assertRaises(Error):
            await self.report.send(101, "p0", 1, 7)
        self.assertEqual(self.local.count, 0)

    async def test_reauthorize_after_render_before_delivery(self):
        def revoke(*args):
            with self.db.tx() as c:
                c.execute("DELETE FROM identities WHERE uid='u0' AND kind='telegram'")
            return build(*args)

        with self.assertRaises(Error):
            await ManualReports(self.db, self.local, revoke).send(101, "p0", 1, 8)
        self.assertEqual(self.local.count, 0)

    async def test_same_chat_reverified_or_source_reissued_during_render(self):
        for i, edits in enumerate(
            [
                [
                    "UPDATE identities SET verified=verified+1 WHERE uid='u0' AND kind='telegram'"
                ],
                [
                    "UPDATE licenses SET generation=generation+1 WHERE uid='u0'",
                    "UPDATE devices SET generation=generation+1 WHERE did='d0'",
                ],
                [
                    "UPDATE profiles SET rev=rev+1 WHERE pid='p0'",
                    "UPDATE devices SET profile_rev=profile_rev+1 WHERE did='d0'",
                ],
            ],
            100,
        ):

            def reissue(*args):
                with self.db.tx() as c:
                    for statement in edits:
                        c.execute(statement)
                return build(*args)

            with self.subTest(case=i), self.assertRaisesRegex(Error, "source_changed"):
                await ManualReports(self.db, self.local, reissue).send(101, "p0", 1, i)
        self.assertEqual(self.local.count, 0)

    async def test_restart_same_update_and_changed_payload(self):
        await self.report.send(101, "p0", 1, 10)
        with self.assertRaisesRegex(Error, "duplicate"):
            await ManualReports(self.db, self.local).send(101, "p0", 1, 10)
        with self.assertRaisesRegex(Error, "cooldown"):
            await self.report.send(101, "p0", 1, 11)
        self.assertEqual(self.local.count, 1)

    async def test_account_default_change_during_render_without_persisting_s1_settings(
        self,
    ):
        def switch_language(*args):
            with self.db.tx() as c:
                c.execute("UPDATE users SET lang='ru' WHERE uid='u0'")
            return build(*args)

        with self.assertRaisesRegex(Error, "source_changed"):
            await ManualReports(self.db, self.local, switch_language).send(
                101, "p0", 1, 22
            )
        self.assertEqual(self.local.count, 0)
        await ManualReports(self.db, self.local).send(101, "p0", 1, 23)
        self.assertIn("Изменение баланса", self.local.items[0][1].caption)
        with self.db.tx() as c:
            self.assertIsNone(
                c.execute("SELECT rev FROM pilot WHERE profile='p0'").fetchone()
            )

    async def test_lane_close_during_preparation_cannot_send(self):
        from kk.telegram_w2 import close_render_lane, _lane_open

        entered, resume = threading.Event(), threading.Event()

        def render(*data):
            entered.set()
            if not resume.wait(4):
                raise AssertionError("slow fixture not released")
            return build(*data)

        manual = ManualReports(self.db, self.local, render)
        task = asyncio.create_task(manual.send(101, "p0", 1, 77))
        self.assertTrue(await asyncio.to_thread(entered.wait, 2))
        closing = asyncio.create_task(close_render_lane(self.db))
        await asyncio.sleep(0)
        self.assertFalse(_lane_open(self.db))
        resume.set()
        try:
            with self.assertRaisesRegex(Error, "render_lane_closed"):
                await asyncio.wait_for(task, 2)
        finally:
            await asyncio.wait_for(closing, 2)
        self.assertEqual(self.local.count, 0)

    async def test_cancel_during_render_suppresses_send(self):
        entered, resume = threading.Event(), threading.Event()

        def paused(*args):
            entered.set()
            resume.wait(2)
            return build(*args)

        service = ManualReports(self.db, self.local, paused)
        task = asyncio.create_task(service.send(101, "p0", 1, 12))
        self.assertTrue(await asyncio.to_thread(entered.wait, 2))
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        with self.assertRaisesRegex(Error, "busy"):
            await service.send(101, "p0", 1, 13)
        resume.set()
        await service.pending
        self.assertEqual(self.local.count, 0)


if __name__ == "__main__":
    unittest.main()
