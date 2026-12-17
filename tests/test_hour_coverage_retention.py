"""Old hourly coverage is not reconstructible once an entering edge has expired."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kk import telemetry as w
from kk.account_stats import AccountStats
from kk.protocol import Error
from tests.test_telemetry import NOW, batch, opening, seed, token

H = NOW + 10                  # start of the hourly row whose left edge ages out
B = H + 3600                  # end of that same row


class CoverageRetention(unittest.TestCase):
    def lab(self, cutoff, following=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        clock = [NOW]
        db = AccountStats(Path(tmp.name) / "lab", clock=lambda: clock[0])
        seed(db, 1)
        send = lambda op, d: w.write(db, token(0), op, d)
        sid = send("sessions", opening())["sid"]
        clock[0] = B + 60
        send("batches", batch(sid, 1, (0, "0"), (20, "5")))
        send("batches", batch(sid, 2, (B - 1 - NOW, "20")))
        if following:
            send("batches", batch(sid, 3, (B + 59 - NOW, "22")))
        def hour():
            with db.tx() as c:
                return dict(c.execute("SELECT * FROM w_hour WHERE sid=? AND at=?", (sid, H)).fetchone())
        initial = hour()
        clock[0] = cutoff + w.P.detail
        w.clean(db)  # real maintenance in disposable SQLite, deterministic clock
        self.assertEqual(hour(), initial)
        return db, sid, hour, initial, send

    def test_expired_left_edge_preserved_when_late_known_adds_right_edge(self):
        cutoff = H - 5
        db, sid, hour, before, send = self.lab(cutoff)
        with db.tx() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM w_point WHERE at=?", (NOW,)).fetchone())
        self.assertEqual(before["covered"], 10)
        packet = batch(sid, 4, (B + 58 - NOW, "0"), (B + 59 - NOW, None))
        with patch.object(w, "_before_boundary", wraps=w._before_boundary) as edge:
            self.assertFalse(send("batches", packet)["duplicate"])
            self.assertEqual(edge.call_count, 2)   # once before and once after, not per point
            self.assertTrue(send("batches", packet)["duplicate"])
            self.assertEqual(edge.call_count, 2)
        self.assertEqual(hour(), before | {"covered": 11})

    def test_late_null_removes_only_the_right_edge(self):
        _, sid, hour, before, send = self.lab(H - 5, following=True)
        self.assertEqual(before["covered"], 11)
        send("batches", batch(sid, 4, (B + 58 - NOW, None)))
        self.assertEqual(hour(), before | {"covered": 10})

    def test_no_crossing_edge_means_completed_hour_is_identical(self):
        _, sid, hour, before, send = self.lab(H - 5)
        send("batches", batch(sid, 4, (B + 58 - NOW, None)))
        self.assertEqual(hour(), before)

    def test_exact_input_cutoff_unchanged_rejection_atomic(self):
        cutoff = H - 5
        db, sid, hour, before, send = self.lab(cutoff)
        with self.assertRaises(Error) as exc:
            send("batches", batch(sid, 4, (cutoff + 3660 - NOW, "1")))
        self.assertEqual(exc.exception.status, 422)
        self.assertEqual(hour(), before)
        with db.tx() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM w_batch WHERE sid=? AND seq=4", (sid,)).fetchone())
        send("batches", batch(sid, 4, (cutoff + 3661 - NOW, "1")))
        self.assertEqual(hour(), before | {"covered": 11})

    def test_earliest_contributing_raw_threshold_both_sides(self):
        for cutoff, safeguarded in [(H - 60, False), (H - 59, True)]:
            with self.subTest(cutoff=cutoff):
                _, sid, hour, before, send = self.lab(cutoff)
                with patch.object(w, "_before_boundary", wraps=w._before_boundary) as edge:
                    send("batches", batch(sid, 4, (B + 58 - NOW, "22")))
                    self.assertEqual(edge.call_count, 2 if safeguarded else 0)
                self.assertEqual(hour(), before | {"covered": 11})
