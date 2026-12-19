import json
import os
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch, AsyncMock
from types import SimpleNamespace
from kk.farm_reports import FarmReports
from tests.test_telemetry import seed, token, AccountStats, Error, NOW


class Delivery(unittest.IsolatedAsyncioTestCase):
    async def test_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.sqlite"
            db = AccountStats(path, clock=lambda: NOW)
            seed(db, 2)
            with db.tx() as c:
                c.execute("UPDATE users SET username='JustFt',role='owner' WHERE uid='u0'")
                c.execute("INSERT INTO identities VALUES('u0','telegram','1234',?)", (NOW,))
            with patch.dict(os.environ, KK_MODE="telegram", KK_OWNER_TELEGRAM="1234",
                            KK_W2_PILOT="1", KK_OWNER_KKID="1000", KK_W2_PROFILES="owner-active"):
                bot = SimpleNamespace(send_document=AsyncMock(return_value=SimpleNamespace(
                    chat=SimpleNamespace(id=1234), message_id=1)))
                server = FarmReports(db, bot, path)
                await server.smoke()
                await server.smoke()
                self.assertEqual(bot.send_document.await_count, 1)
                payload = dict(kind="interval", run="a"*32, at=NOW, rows=[], events=[], stars=[], meta={"source":"MAIN"})
                raw = json.dumps(payload)
                d = dict(schema=2, rev=1, id="c"*32, index=1, count=2, farm=raw[:12])
                with self.assertRaises(Error):
                    await server.accept(token(1), d)
                for instance in [server, None]:
                    instance = instance or FarmReports(db, bot, path)
                    self.assertEqual((await instance.accept(token(0), d))["received"], 1)
                    self.assertTrue((await instance.accept(token(0), dict(d,index=2,farm=raw[12:])))["delivered"])
                self.assertEqual(bot.send_document.await_count, 2)
                self.assertEqual(bot.send_document.await_args.args[0], 1234)
                self.assertTrue(bot.send_document.await_args.args[1].filename.startswith("KK-MAIN-"))
                for meta in ({}, {"source":"ALT"}):
                    with self.assertRaises(Error):
                        await server.accept(token(0), dict(d,id="d"*32,count=1,farm=json.dumps(dict(payload,meta=meta))))
                self.assertEqual(bot.send_document.await_count, 2)
                with self.assertRaises(Error):
                    await server.accept(token(0), dict(d,id="b"*32,count=1,farm=json.dumps(dict(payload,chat=1))))
                with db.tx() as c:
                    c.execute("UPDATE w_consent SET diagnostics=0")
                with self.assertRaises(Error):
                    await server.accept(token(0), d)
