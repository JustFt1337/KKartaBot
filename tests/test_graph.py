from unittest.mock import patch, AsyncMock
from kk.pipeline import Telegram
from kk.telegram_w2 import ManualReports
from kk.telemetry_classic import window
from tests import test_telemetry as lab, test_telegram_w2 as tg
import unittest


class Graph(unittest.TestCase):
    setUp = lab.Telemetry.setUp
    send = lab.Telemetry.send
    read = lab.Telemetry.read

    def test_short_gap_and_chunk_refresh(self):
        self.now += 15
        d = lab.batch(self.sid, 1, (0, "12"), (5, "22"), (10, "24"), (15, "30"))
        d["points"][1]["event"] = "disconnect"
        d["points"][2]["event"] = "reconnect"
        self.send("batches", d)
        full = self.read("graph", hours=3, known=[])
        self.assertAlmostEqual(full["coverage"], 2 / 3)
        self.assertEqual(
            self.read("graph", hours=3, known=full["manifest"])["chunks"], {}
        )
        self.assertEqual(
            sum(r["covered"] for r in lab.Telemetry.series(self, "hour")), 10
        )

    def test_gaps_and_large_integer(self):
        amount = 10**28
        for seq, t, kind in [(1, 0, "disconnect"), (2, 185, "reconnect")]:
            self.now = lab.NOW + t + 5
            packet = lab.batch(
                self.sid, seq, (t, str(amount)), (t + 5, str(amount - 3))
            )
            packet["points"][0].update(phase="gather", buffs=dict(haste=8))
            packet["points"][2 - seq]["event"] = kind
            self.send("batches", packet)
            self.assertTrue(self.send("batches", packet)["duplicate"])
        for h in (0, 1, 3, 6, 12, 24, 48):
            model = self.read("graph", hours=h)
            self.assertEqual(model["points"][1][2], "-0.6")
            self.assertIsNone(model["points"][2][2])
            self.assertEqual(model["phases"], dict(gather=10, unknown=180))
            self.assertAlmostEqual(model["coverage"], 10 / 190)
        with self.db.tx() as c:
            rows = c.execute(
                "SELECT * FROM w_point LEFT JOIN w_activity USING(sid,at) LEFT JOIN w_marker USING(sid,at) ORDER BY at"
            ).fetchall()
            classic = window(
                rows,
                dict(sid=self.sid, started=lab.NOW, base=str(amount)),
                lab.NOW,
                self.now,
            )
            self.assertEqual(classic["tracks"]["haste"], [(0, 8), (185, 8)])
            self.assertEqual(len(classic["rates"]), 2)
            self.assertEqual(classic["phases"]["unknown"], 180)
            with self.assertRaises(lab.Error):
                lab.w.owner(c, "u1", "graph", dict(pid="p0", hours=1), self.now)
            c.execute("DELETE FROM w_point")
            for table in ("w_marker", "w_activity"):
                self.assertEqual(
                    c.execute("SELECT count(*) FROM " + table).fetchone()[0], 0
                )


class Pilot(unittest.IsolatedAsyncioTestCase):
    setUp = tg.ManualClassic.setUp

    @patch.dict(
        "os.environ",
        KK_MODE="telegram",
        KK_W2_PILOT="1",
        KK_W2_OWNER_UID="u0",
        KK_W2_PROFILES="p0",
        KK_W26_DELIVERY="1",
        KK_W25_REPORTS="1",
    )
    async def test_pilot(self):
        with self.db.tx() as c:
            c.execute("UPDATE users SET username='JustFt',role='owner' WHERE uid='u0'")
        bot = AsyncMock()
        bot.send_document.return_value.document.file_id = "sample"
        with self.assertRaises(lab.Error):
            await ManualReports(self.db, Telegram(bot)).send(202, "p0", 1, 22)
        await ManualReports(self.db, Telegram(bot)).send(101, "p0", 1, 23, 3)
        bot.send_document.assert_awaited_once()
        args = bot.send_document.await_args
        self.assertNotIn("Synthetic", args.kwargs["caption"])
        self.assertEqual(args.args[0], 101)
        self.assertTrue(args.args[1].data.startswith(b"\x89PNG"))

    @patch.dict(
        "os.environ",
        KK_MODE="telegram",
        KK_W2_PILOT="1",
        KK_W2_OWNER_UID="u0",
        KK_W2_PROFILES="p0",
        KK_W26_DELIVERY="1",
        KK_W25_REPORTS="1",
    )
    async def test_stats_route_is_not_the_stats_panel_toggle(self):
        from kk.account_bot import Cabinet
        from kk.account_stats import snapshot
        from types import SimpleNamespace

        with self.db.tx() as c:
            prefs = snapshot(c, "u0", "p0", self.now)
        ui = Cabinet(
            SimpleNamespace(origin="https://fixture.invalid"),
            SimpleNamespace(id=101, language_code="en"),
            1,
        )
        ui.call = AsyncMock(return_value=prefs)
        self.assertIn("KK Classic", await ui.statistics("stats", "p0"))
        self.assertEqual(
            len(
                [
                    b
                    for row in ui.rows
                    for b in row
                    if (b.callback_data or "").startswith("a:w25:")
                ]
            ),
            7,
        )
        ui.call.assert_awaited_once_with("stats", pid="p0")
