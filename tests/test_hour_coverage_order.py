"""Integration regressions for UTC-hour coverage with delayed history batches."""
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from kk import telemetry as w
from kk.account_stats import AccountStats
from kk.protocol import Error
from tests.test_telemetry import NOW, batch, opening, seed, token


class CoverageOrder(unittest.TestCase):
    def lab(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        clock = [NOW]  # 10 seconds before a UTC hour
        db = AccountStats(Path(tmp.name) / "isolated", clock=lambda: clock[0])
        seed(db, 1)
        send = lambda op, d: w.write(db, token(0), op, d)
        sid = send("sessions", opening())["sid"]
        clock[0] += 300
        def read(op, **d):
            with db.tx() as c:
                return w.owner(c, "u0", op, dict(pid="p0", **d), clock[0])
        return send, read, sid

    def observe(self, packets):
        send, read, sid = self.lab()
        for seq, t, honey in packets:
            send("batches", batch(sid, seq, (t, honey)))
        def series(step):
            return read("range", sid=sid, step=step,
                        **{"from": NOW - 3600, "to": NOW + 3600})["rows"]
        return ([(r["at"] - NOW, r["honey"]) for r in series("raw")],
                [r["covered"] for r in series("hour")],
                Decimal(read("latest")["rows"][0]["session"]["coverage"]))

    def test_reverse_batch_order_crosses_utc_hour(self):
        packets = [(1, 0, "0"), (2, 20, "20")]
        expected = ([(0, "0"), (20, "20")], [10, 10], Decimal(1))
        self.assertEqual(self.observe(packets), expected)
        self.assertEqual(self.observe(reversed(packets)), expected)

    def test_late_unknown_splits_existing_crossing_edge(self):
        packets = [(1, 0, "10"), (2, 5, None), (3, 20, "0")]
        expected = ([(0, "10"), (5, None), (20, "0")], [0, 0], Decimal(0))
        self.assertEqual(self.observe(packets), expected)
        self.assertEqual(self.observe([packets[0], packets[2], packets[1]]), expected)

    def test_bounded_recompute_retry_and_erasure(self):
        send, read, sid = self.lab()
        crossing = batch(sid, 1, (0, "5"), (20, "10"))
        with patch.object(w, "aggregate", wraps=w.aggregate) as aggregate:
            send("batches", crossing)
            self.assertEqual(sorted(call.args[2] for call in aggregate.call_args_list),
                             [NOW + 10 - 3600, NOW + 10])
            aggregate.reset_mock()
            self.assertTrue(send("batches", crossing)["duplicate"])
            aggregate.assert_not_called()
            send("batches", batch(sid, 2, (200, "15")))
            self.assertEqual([call.args[2] for call in aggregate.call_args_list], [NOW + 10])
            aggregate.reset_mock()
            read("erase", rev=1)
            with self.assertRaises(Error):
                send("batches", crossing)
            aggregate.assert_not_called()
        for step in ("raw", "hour"):
            self.assertEqual(read("range", sid=sid, step=step,
                                  **{"from": NOW - 3600, "to": NOW + 3600})["rows"], [])
