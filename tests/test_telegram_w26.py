"""Fixture-only diagnostic delivery. No real Telegram account, network or user data."""

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from aiogram import Bot
from aiogram.types import Update
from kk import telemetry
from kk.account_bot import dispatcher
from kk.account_stats import AccountStats
from kk.pipeline import Local
from kk.protocol import Error
from kk.telegram_w26 import Documents, Receipts, install, latest, render
from tests.test_telemetry import NOW, seed, token, prefs


class Capture(Local):
    def __init__(self):
        super().__init__()
        self.documents = []

    async def document(self, chat, name, mime, body):
        self.documents.append((chat, name, mime, body))
        return await super().document(chat, name, mime, body)


class Diagnostics(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        env = patch.dict(
            os.environ,
            {
                "KK_MODE": "local",
                "KK_W2_LAB": "1",
                "KK_W26_REPORTS": "1",
                "KK_W25_REPORTS": "0",
            },
        )
        env.start()
        self.addCleanup(env.stop)
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.now = NOW
        self.db = AccountStats(
            Path(t.name) / "lab", clock=lambda: self.now
        )  # standard 007
        seed(self.db, 2)
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO identities VALUES('u0','telegram','101',?)", (self.now,)
            )
            c.execute(
                "INSERT INTO identities VALUES('u1','telegram','202',?)", (self.now,)
            )
            c.execute("UPDATE licenses SET features='[\"diagnostics\"]' WHERE uid='u0'")
            for i in range(2):
                telemetry.owner(
                    c,
                    f"u{i}",
                    "consent",
                    dict(
                        pid=f"p{i}",
                        rev=1,
                        stats=False,
                        history=False,
                        bag=False,
                        inventory=False,
                        diagnostics=True,
                    ),
                    self.now,
                )
        install(self.db, local_diagnostics=True)
        self.sink = Capture()

    def post(self, event="a" * 32, reason="kick", i=0, rev=2, **extra):
        return telemetry.write(
            self.db,
            token(i),
            "incidents",
            dict(schema=1, id=event, rev=rev, reason=reason, **extra),
        )

    async def test_real_private_callback_and_exact_document_shape(self):
        self.assertEqual(self.post(), {"ok": True})
        row = latest(self.db, 101, "p0")
        self.assertEqual(row["reason"], "kick")
        dp = dispatcher(Mock(db=self.db), self.sink)
        bot = Bot("100:placeholder")
        bot.session = AsyncMock()

        async def feed(chat, sender, i, kind="private"):
            q = {
                "id": "local",
                "from": {"id": sender, "is_bot": False, "first_name": "Demo"},
                "message": {
                    "chat": {"id": chat, "type": kind},
                    "message_id": 1,
                    "date": 1,
                },
                "chat_instance": "test",
                "data": "a:w26:" + row["ref"],
            }
            await dp.feed_update(
                bot, Update.model_validate({"update_id": i, "callback_query": q})
            )

        await feed(-5, 101, 1, "group")
        await feed(102, 101, 2)
        await feed(202, 202, 3)
        self.assertEqual(self.sink.count, 0)
        await feed(101, 101, 4)
        await feed(101, 101, 4)  # duplicate update cannot send twice
        self.assertEqual(self.sink.count, 1)
        chat, name, mime, body = self.sink.documents[0]
        self.assertEqual(
            (chat, name, mime), (101, "KK-Disconnect.json", "application/json")
        )
        self.assertEqual(
            json.loads(body),
            {
                "schema": "kk.diagnostics.receipt/1",
                "reason": "kick",
                "received_at": NOW,
            },
        )
        self.assertNotIn(b"a" * 32, body)
        self.assertNotIn(b"p0", body)
        with self.db.tx() as c:
            self.assertIsNone(
                c.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='w25_schedule'"
                ).fetchone()
            )

    async def test_one_attempt_per_incident_across_distinct_updates(self):
        class Lost(Local):
            async def document(self, chat, name, mime, body):
                self.count += 1
                raise TimeoutError("synthetic: outcome uncertain")

        self.post()
        ref = latest(self.db, 101, "p0")["ref"]
        lost = Lost()
        with self.assertRaises(TimeoutError):
            await Documents(self.db, lost).send(101, ref, 220)
        with self.assertRaises(Error):
            await Documents(self.db, lost).send(101, ref, 221)
        self.assertEqual(lost.count, 1)
        self.assertIsNone(latest(self.db, 101, "p0"))
        self.post(event="e" * 32)
        ref = latest(self.db, 101, "p0")["ref"]
        values = await asyncio.gather(
            Documents(self.db, self.sink).send(101, ref, 222),
            Documents(self.db, self.sink).send(101, ref, 223),
            return_exceptions=True,
        )
        self.assertEqual(self.sink.count, 1)
        self.assertEqual(sum(isinstance(x, Error) for x in values), 1)

    async def test_real_account_menu_is_independent_of_statistics(self):
        from aiogram.types import User
        from kk.account_bot import Cabinet
        from kk.accounts import Accounts
        from kk.cabinet import MemoryMail

        accounts = Accounts(self.db, MemoryMail())
        sender = User(id=101, is_bot=False, first_name="Fixture", language_code="en")

        def ui():
            return Cabinet(accounts, sender, 41)

        page = ui()
        await page.screen("home")
        self.assertIn("w2d", str(page.rows))
        page = ui()
        await page.screen("w2d")
        self.assertIn("p0", str(page.rows))
        self.assertNotIn("p1", str(page.rows))
        self.post(reason="unknown")
        page = ui()
        title = await page.screen("w2d:p0")
        # The account locale, not the Telegram client locale, controls this screen.
        self.assertIn("Причина не указана", title)
        self.assertIn("Принято сервером:", title)
        self.assertIn("не подтверждённая причина", title)
        self.assertNotIn("unknown", title)
        self.assertIn("w26:", str(page.rows))
        urls = [b.url for r in page.rows for b in r if b.url]
        self.assertEqual(urls, [accounts.origin + "/account"])
        with self.db.tx() as c:
            c.execute("UPDATE users SET lang='en' WHERE uid='u0'")
        english = await ui().screen("w2d:p0")
        self.assertIn("Reason unknown", english)
        self.assertIn("Received by server:", english)
        self.assertIn("not a verified cause", english)
        with self.assertRaises(Error):
            await ui().screen("w2d:p1")

    async def test_no_backfill_or_duplicate_registration_after_restart(self):
        self.post()
        before = latest(self.db, 101, "p0")
        self.post()
        self.assertEqual(before, latest(self.db, 101, "p0"))
        # New process/object with the same persisted 007 DB cannot assert source for older rows.
        reopened = AccountStats(self.db.path, clock=lambda: self.now)
        install(reopened, local_diagnostics=True)
        self.assertIsNone(latest(reopened, 101, "p0"))
        telemetry.write(
            reopened,
            token(0),
            "incidents",
            dict(schema=1, id="a" * 32, rev=2, reason="kick"),
        )
        self.assertIsNone(latest(reopened, 101, "p0"))
        self.assertEqual(len(reopened.w26_receipts.items), 0)
        telemetry.write(
            reopened,
            token(0),
            "incidents",
            dict(schema=1, id="b" * 32, rev=2, reason="unknown"),
        )
        self.assertEqual(latest(reopened, 101, "p0")["reason"], "unknown")

    async def test_no_payload_expansion_and_safe_revision(self):
        with self.assertRaises(Error):
            self.post(message="arbitrary raw log")
        with self.assertRaises(Error):
            self.post(reason="free text")
        with self.assertRaises(Error):
            self.post(rev=1)
        self.assertIsNone(latest(self.db, 101, "p0"))
        self.post()
        with self.assertRaises(Error):
            self.post(reason="unknown")  # same id, different meaning
        self.assertEqual(len(self.db.w26_receipts.items), 1)
        with self.db.tx() as c:
            c.execute("UPDATE w_scope SET diagnostics=0 WHERE did='d0'")
        self.assertIsNone(latest(self.db, 101, "p0"))

    async def test_expiry_erasure_regrant_and_commit_failure(self):
        self.post()
        self.now += telemetry.P.diagnostics
        self.assertIsNone(latest(self.db, 101, "p0"))
        self.assertEqual(len(self.db.w26_receipts.items), 0)
        self.now = NOW + 1
        self.post(event="b" * 32)
        with self.db.tx() as c:
            telemetry.owner(
                c, "u0", "erase", {"pid": "p0", "rev": 2, "password": "test"}, self.now
            )
            telemetry.owner(
                c,
                "u0",
                "consent",
                dict(
                    pid="p0",
                    rev=3,
                    stats=False,
                    history=False,
                    bag=False,
                    inventory=False,
                    diagnostics=True,
                ),
                self.now,
            )
        self.assertIsNone(latest(self.db, 101, "p0"))
        from contextlib import contextmanager

        factory = self.db.tx

        @contextmanager
        def rollback():
            with factory() as c:
                yield c
                raise RuntimeError("artificial rollback")

        before = len(self.db.w26_receipts.items)
        with patch.object(self.db, "tx", rollback), self.assertRaises(RuntimeError):
            self.post(event="c" * 32, rev=4)
        self.assertEqual(len(self.db.w26_receipts.items), before)
        with factory() as c:
            self.assertIsNone(
                c.execute("SELECT 1 FROM w_incident WHERE id=?", ("c" * 32,)).fetchone()
            )

    async def test_revoke_during_encoding_and_no_nonlocal_sink(self):
        self.post()
        ref = latest(self.db, 101, "p0")["ref"]

        def revoke(payload):
            with self.db.tx() as c:
                c.execute("DELETE FROM identities WHERE uid='u0' AND kind='telegram'")
            return render(payload)

        with self.assertRaises(Error):
            await Documents(self.db, AsyncMock()).send(101, ref, 20)
        with self.assertRaises(Error):
            await Documents(self.db, self.sink, revoke).send(101, ref, 21)
        self.assertEqual(self.sink.count, 0)
        with patch.dict(os.environ, {"KK_MODE": "telegram"}):
            with self.assertRaisesRegex(Error, "lab_disabled"):
                await Documents(self.db, self.sink).send(101, ref, 22)

    async def test_prior_receipt_not_rebound_to_reissued_authority(self):
        for i, edits in enumerate(
            [
                [
                    "UPDATE licenses SET generation=generation+1 WHERE uid='u0'",
                    "UPDATE devices SET generation=generation+1 WHERE did='d0'",
                ],
                [
                    "UPDATE profiles SET rev=rev+1 WHERE pid='p0'",
                    "UPDATE devices SET profile_rev=profile_rev+1 WHERE did='d0'",
                ],
            ],
            1,
        ):
            ident = f"{i:032x}"
            self.post(event=ident)
            ref = latest(self.db, 101, "p0")["ref"]
            with self.db.tx() as c:
                for stmt in edits:
                    c.execute(stmt)
            with self.subTest(case=i):
                self.assertIsNone(latest(self.db, 101, "p0"))
                with self.assertRaises(Error):
                    await Documents(self.db, self.sink).send(101, ref, 500 + i)
                self.assertEqual(self.sink.count, 0)
                self.post(event=ident)  # idempotent retry cannot refresh provenance
                self.assertIsNone(latest(self.db, 101, "p0"))
        self.post(event="f" * 32)  # truly new observation under the new authority
        await Documents(self.db, self.sink).send(
            101, latest(self.db, 101, "p0")["ref"], 510
        )
        self.assertEqual(self.sink.count, 1)

    async def test_registry_is_bounded_and_no_default_activation(self):
        self.db.w26_receipts = Receipts(limit=2)
        for event in ("a", "b", "c"):
            self.post(event=event * 32)
        self.assertEqual(len(self.db.w26_receipts.items), 2)
        generic = AccountStats(self.db.path, clock=lambda: self.now)
        install(generic)
        with self.assertRaisesRegex(Error, "lab_disabled"):
            latest(generic, 101, "p0")
        with patch.dict(os.environ, {"KK_W26_REPORTS": "0"}):
            self.post(event="e" * 32)
            with self.assertRaisesRegex(Error, "lab_disabled"):
                latest(self.db, 101, "p0")
        # Disabled events are never retroactively promoted.
        self.assertTrue(
            all(x.incident != "e" * 32 for x in self.db.w26_receipts.items.values())
        )


if __name__ == "__main__":
    unittest.main()
