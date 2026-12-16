import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import SendMessage
from aiohttp.test_utils import TestClient, TestServer

from kk.admin import action, backup
from kk.api import application
from kk.bot import change, dispatcher, menu
from kk.pipeline import Local, Worker
from kk.protocol import DEFAULT, SCENES, Error, build, decode, wire
from kk.storage import Grant, Store, digest, quiet

NOW = 1797452400


def grant(n):
    return Grant(
        "owner" + str(n),
        "profile" + str(n),
        n,
        digest(("test" + str(n)).encode()),
        NOW + 10000,
    )


class Cases(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "kk.sqlite"
        self.now = NOW
        self.a, self.b = grant(1), grant(2)
        self.db = self.restart()
        self.t = Local()
        self.w = Worker(self.db, self.t)
        self.p = dict(DEFAULT, upload=True, auto=True, alerts=["bag_full"])
        for g in (self.a, self.b):
            self.db.update(g, 1, self.p)
        self.raw = wire("partial", NOW, 2)
        self.d = decode(self.raw)

    def restart(self):
        return Store(self.path, [self.a, self.b], lambda: self.now)

    def submit(self, g=None):
        return self.db.accept(g or self.a, self.raw, self.d)

    async def client(self):
        c = TestClient(TestServer(application(self.db, self.t, False)))
        await c.start_server()
        self.addAsyncCleanup(c.close)
        return c

    def test_auto_pilot_bootstrap(self):
        from kk.bootstrap import pilot_config, pilot_path

        path = Path(self.tmp.name) / "fresh.sqlite"
        env = {"KK_TEST_CHAT": "123", "KK_BOT_USERNAME": "KKarta_app"}
        p = pilot_config(env, path, "telegram", create=True, now=NOW)
        self.assertTrue(p["secret"].startswith("KK-"))
        self.assertGreaterEqual(len(p["secret"]), 46)
        self.assertEqual(p["until"], NOW + 7 * 86400)
        self.assertEqual(pilot_path(path).stat().st_mode & 0o777, 0o600)
        self.assertEqual(p, pilot_config(env, path, "telegram", now=NOW + 1))
        with self.assertRaises(Error):
            pilot_config(dict(env, KK_TEST_CHAT="124"), path, "telegram", now=NOW)
        with self.assertRaises(Error):
            pilot_config(env, path, "telegram", create=True, now=p["until"])
        with self.assertRaises(Error):
            pilot_config(dict(env, KK_TEST_SECRET="partial"), path, "telegram", now=NOW)
        path.touch()
        pilot_path(path).unlink()
        with self.assertRaises(Error):
            pilot_config(env, path, "telegram", create=True, now=NOW)

    def test_explicit_runtime_mode(self):
        from kk.__main__ import configured_token, runtime_mode

        self.assertEqual(runtime_mode({"KK_MODE": "local"}), "local")
        self.assertEqual(runtime_mode({"KK_MODE": "telegram", "KK_BOT_TOKEN": "dummy"}), "telegram")
        self.assertEqual(runtime_mode({"KK_MODE": "telegram", "BOT_TOKEN": "dummy"}), "telegram")
        self.assertEqual(configured_token({"BOT_TOKEN": "dummy"}), "dummy")
        for env in (
            {},
            {"KK_MODE": "telegram"},
            {"KK_MODE": "local", "KK_BOT_TOKEN": "dummy"},
            {"KK_MODE": "local", "BOT_TOKEN": "dummy"},
            {"KK_MODE": "telegram", "BOT_TOKEN": "a", "KK_BOT_TOKEN": "b"},
        ):
            with self.assertRaises(Error):
                runtime_mode(env)

    async def test_polling_readiness(self):
        ready = False
        c = TestClient(TestServer(application(self.db, self.t, False, readiness=lambda: ready)))
        await c.start_server()
        self.addAsyncCleanup(c.close)
        self.assertEqual((await c.get("/health")).status, 503)
        ready = True
        response = await c.get("/health")
        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    async def test_health_rate_limit(self):
        c = await self.client()
        for _ in range(120):
            self.assertEqual((await c.get("/health")).status, 200)
        self.assertEqual((await c.get("/health")).status, 429)

    def test_same_end_after_consent_toggle(self):
        self.submit()
        j = self.db.take()[0]
        self.db.take(j["id"])
        self.db.update(self.a, 2, DEFAULT)
        self.db.update(self.a, 3, self.p)
        raw = wire("session", NOW, 4)
        self.assertEqual(self.db.accept(self.a, raw, decode(raw)), "queued")
        self.db.complete(j["id"], "sent", "stale")
        latest = self.db.latest(self.a)
        self.assertEqual(latest["status"], "queued")
        self.assertIsNone(latest["file_id"])
        self.assertEqual(latest["summary"]["net"], 397200000000000)

    async def test_api(self):
        c = await self.client()
        h = {"Authorization": "Bearer test1", "Content-Type": "application/json"}
        self.assertEqual((await c.get("/health")).status, 200)
        self.assertEqual((await c.get("/kk/me")).status, 404)
        self.assertEqual(
            (
                await c.post("/kk/stats", headers={"Authorization": "Bearer legacy"})
            ).status,
            401,
        )
        self.assertEqual(
            (await (await c.get("/kk/stats/preferences", headers=h)).json())["rev"], 2
        )
        for raw, status in [
            (b"{}", 422),
            (b"x" * 524289, 413),
            (wire("partial", NOW, 1), 409),
            (self.raw, 202),
            (self.raw, 202),
            (self.raw + b" ", 409),
        ]:
            r = await c.post("/kk/stats", headers=h, data=raw)
            self.assertEqual(r.status, status)
        for _ in range(60):
            r = await c.get("/kk/stats/registry", headers=h)
        self.assertEqual(r.status, 429)
        self.assertIn("Retry-After", r.headers)

    async def test_end_to_end(self):
        c = await self.client()
        raw = wire("session", NOW, 2)
        r = await c.post(
            "/kk/stats",
            headers={
                "Authorization": "Bearer test1",
                "Content-Type": "application/json",
            },
            data=raw,
        )
        self.assertEqual(r.status, 202)
        self.t.send = AsyncMock(return_value="file")
        await self.w.step()
        g, result = self.t.send.await_args.args
        self.assertEqual(g, 1)
        self.assertTrue(result.png.startswith(b"\x89PNG"))
        self.assertIn("397,2", result.caption)
        self.assertEqual(self.db.latest(self.a)["file_id"], "file")
        self.assertIsNone(self.db.latest(self.b))
        with self.db.tx() as c:
            self.assertEqual(c.execute("select count(*) from jobs").fetchone()[0], 0)

    def test_revocation(self):
        self.submit()
        self.db.revoke(self.a)
        self.assertIsNone(self.db.take())
        self.assertEqual(self.db.latest(self.a)["status"], "cancelled")
        with self.assertRaises(Error):
            self.db.token("test1")
        self.now += 10001
        with self.assertRaises(Error):
            self.db.latest(self.a)

    async def test_during_render(self):
        self.submit()

        def revoke(*args):
            self.db.revoke(self.a)

        self.w.render = revoke
        await self.w.step()
        self.assertEqual(self.t.count, 0)

    def test_restart(self):
        self.submit()
        self.db.take()
        db = self.restart()
        j, *_ = db.take()
        db.take(j["id"])
        db = self.restart()
        self.assertEqual(db.latest(self.a)["status"], "unknown")
        self.assertIsNone(db.take())

    def test_cas_and_late(self):
        self.submit()
        r = wire("partial", NOW - 1, 2)
        with self.assertRaises(Error):
            self.db.accept(self.a, r, decode(r))
        self.db.update(self.a, 2, DEFAULT)
        with self.assertRaises(Error):
            self.db.update(self.a, 2, self.p)
        self.assertIsNone(self.db.latest(self.a))
        self.assertIsNone(self.db.take())

    async def test_queue(self):
        self.db.limit = 1
        results = await asyncio.gather(
            *(asyncio.to_thread(self.submit) for i in range(6))
        )
        self.assertEqual(results.count("duplicate"), 5)
        with self.assertRaises(Error) as e:
            self.submit(self.b)
        self.assertEqual(e.exception.status, 503)
        self.assertIsNone(self.db.latest(self.b))
        self.now += 1800
        self.assertIsNone(self.db.take())
        self.assertEqual(self.db.latest(self.a)["status"], "expired")
        self.assertEqual(self.submit(self.b), "queued")

    def test_suppressed(self):
        self.db.update(self.a, 2, dict(self.p, auto=False))
        raw = wire("partial", NOW, 3)
        self.assertEqual(self.db.accept(self.a, raw, decode(raw)), "suppressed")
        self.assertIsNone(self.db.take())
        self.assertTrue(quiet(dict(self.p, quiet=[1320, 480]), 0))
        self.assertFalse(quiet(dict(self.p, quiet=[1320, 480]), 8 * 3600))

    async def test_alert(self):
        self.submit()
        raw = wire("bag_full", NOW, 2)
        self.db.accept(self.a, raw, decode(raw))
        self.assertEqual(self.db.accept(self.a, raw, decode(raw)), "duplicate")
        self.assertEqual(self.db.latest(self.a)["summary"]["net"], -25)
        raw = wire("planter_ready", NOW, 2)
        with self.assertRaises(Error):
            self.db.accept(self.a, raw, decode(raw))

    async def test_retry_and_unknown(self):
        self.submit()
        self.t.send = AsyncMock(
            side_effect=[
                TelegramRetryAfter(SendMessage(chat_id=1, text="a"), "wait", 7),
                TimeoutError(),
            ]
        )
        with patch("kk.protocol.render", side_effect=RuntimeError()):
            await self.w.step()
            self.assertIsNone(self.t.send.await_args.args[1].png)
            self.now += 6
            self.assertFalse(await self.w.step())
            self.now += 1
            await self.w.step()
        self.assertEqual(self.db.latest(self.a)["status"], "unknown")
        self.assertFalse(await self.w.step())

    def test_late_result(self):
        self.submit()
        j = self.db.take()[0]
        self.db.take(j["id"])
        self.now += 90
        raw = wire("partial", self.now, 2)
        self.db.accept(self.a, raw, decode(raw))
        self.db.complete(j["id"], "sent", "stale")
        self.assertIsNone(self.db.latest(self.a)["file_id"])

    def test_backup(self):
        self.submit()
        out = self.path.with_suffix(".json")
        backup(self.path, out)
        self.assertFalse(json.loads(out.read_text())[0]["settings"]["upload"])
        self.assertNotIn("summary", out.read_text())
        action(self.path, self.a.profile, "revoke")
        self.assertFalse(self.db.info(self.a)["enabled"])

    async def test_bot(self):
        self.t.send = AsyncMock()
        dp = dispatcher(self.db, self.t)
        cb = dp.callback_query.handlers[0].callback
        q = Mock()
        q.from_user.id = 1
        q.message.chat.id = 2
        q.data = "kk:test:2"
        q.answer = AsyncMock()
        q.message.edit_text = AsyncMock()
        await cb(q)
        self.t.send.assert_not_awaited()
        q.message.chat.id = 1
        q.data = "kk:lang:2"
        await cb(q)
        self.assertIn("Settings", q.message.edit_text.await_args.args[0])
        q.data = "kk:test:3"
        await cb(q)
        self.assertIn("Synthetic", self.t.send.await_args.args[1].caption)
        self.assertIsNone(self.db.latest(self.a))

    def test_visibility(self):
        self.submit()
        p = change(self.p, "stats")
        self.assertNotIn(
            "🎟", build("partial", NOW, 2, p, self.db.latest(self.a)["summary"]).caption
        )
        self.assertIn("Статистика", menu(self.db.info(self.a), None)[0])

    def test_columns(self):
        for key in SCENES:
            raw = wire(key, NOW, 2)
            self.assertEqual(decode(raw)[0], key)
            self.assertLess(len(raw), 150000)
            for invalid in [
                raw.replace(b'"at_s":[', b'"at_s":[4,', 1),
                raw.replace(b'"observed_at":', b'"observed_at":0,"observed_at":', 1),
            ]:
                with self.assertRaises(Error):
                    decode(invalid)

    def test_diagnostics_boundary(self):
        from kk.diagnostics import KKError, content_hash, prepare_report

        r = dict(
            schema="kk.diagnostics.report/1",
            report_id="a" * 16,
            tokens=4,
            authorization="sample",
            tokenlink=">=7",
        )
        _, clean = prepare_report(r)
        self.assertEqual(clean["tokens"], 4)
        self.assertEqual(clean["authorization"], "[REDACTED]")
        self.assertEqual(
            content_hash(clean), content_hash(dict(reversed(list(clean.items()))))
        )
        with self.assertRaises(KKError):
            prepare_report(dict(r, schema="kk.stats/1"))
        with self.assertRaises(Error):
            decode(json.dumps(r).encode())

    async def test_latest_repeat(self):
        self.submit()
        self.t.send = AsyncMock(return_value="tg-file")
        await self.w.step()
        self.db.revoke(self.a)
        dp = dispatcher(self.db, self.t)
        q = Mock()
        q.from_user.id = 1
        q.message.chat.id = 1
        q.data = "kk:latest:2"
        q.answer = AsyncMock()
        await dp.callback_query.handlers[0].callback(q)
        self.assertEqual(self.t.send.await_args.args[1].png, "tg-file")

    def test_permission_replacement(self):
        from dataclasses import replace

        self.submit()
        with self.assertRaises(Error):
            self.db.latest(replace(self.a, owner="other"))
        with self.assertRaises(Error):
            self.db.latest(replace(self.a, chat=102))
        self.a = replace(self.a, device=digest(b"new"))
        db = self.restart()
        self.assertIsNone(db.take())
        with self.assertRaises(Error):
            db.token("test1")
