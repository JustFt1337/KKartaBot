from copy import deepcopy
from datetime import datetime
import unittest

from contract import FIXTURE, Invalid, compare, ingest, lookup, normalized_window, threshold


def utc(s):
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


T = utc("2024-02-29T05:30:00Z")


def sample(period="daily", when=T):
    a, b = normalized_window(period, when, FIXTURE.reset_hour_utc)
    return dict(schema=1, source=FIXTURE.id, category=FIXTURE.category, period=period,
                start=a, end=b, as_of=when, captured_at=when + 1, depth=3,
                completeness="full-prefix",
                rows=[dict(rank=1, player="fixture:alpha", score="9007199254740993"),
                      dict(rank=2, player="fixture:beta", score="9007199254740992"),
                      dict(rank=3, player="fixture:gamma", score="0")])


class LeaderboardContract(unittest.TestCase):
    def test_exact_scores_and_zero_cutoff(self):
        s = ingest(sample())
        self.assertEqual(lookup(s, "fixture:alpha")["score"], "9007199254740993")
        self.assertEqual(threshold(s), "0")

    def test_absence_has_no_imputed_rank(self):
        d = sample()
        self.assertEqual(lookup(ingest(d), "fixture:other"),
                         dict(status="not-in-covered-prefix", rank=None, score=None))
        d["rows"].pop(1)
        d["completeness"] = "partial"
        self.assertIsNone(threshold(ingest(d)))
        self.assertEqual(lookup(ingest(d), "fixture:other")["status"], "unknown")

    def test_partial_never_elevates_to_full(self):
        d = sample()
        d["completeness"] = "partial"
        self.assertIsNone(threshold(ingest(d)))
        d["rows"] = []
        self.assertEqual(lookup(ingest(d), "fixture:alpha")["status"], "unknown")

    def test_reset_boundary_and_leap_day(self):
        self.assertEqual(normalized_window("daily", T, 6),
                         (utc("2024-02-28T06:00:00Z"), utc("2024-02-29T06:00:00Z")))
        later = utc("2024-02-29T06:00:00Z")
        self.assertEqual(normalized_window("daily", later, 6),
                         (later, utc("2024-03-01T06:00:00Z")))
        self.assertEqual(normalized_window("monthly", T, 6),
                         (utc("2024-02-01T06:00:00Z"), utc("2024-03-01T06:00:00Z")))
        self.assertEqual(normalized_window("monthly", utc("2025-01-01T05:59:59Z"), 6),
                         (utc("2024-12-01T06:00:00Z"), utc("2025-01-01T06:00:00Z")))
        self.assertEqual(normalized_window("all-time", T, 6), (None, None))

    def test_rank_movement_source_and_period(self):
        a, b = sample(), sample(when=T + 86400)
        b["rows"][0]["player"], b["rows"][1]["player"] = b["rows"][1]["player"], b["rows"][0]["player"]
        diff = compare(ingest(a), ingest(b), "fixture:beta")
        self.assertEqual(diff["places_gained"], 1)
        self.assertFalse(diff["same_window"])
        self.assertIsNone(compare(ingest(a), ingest(b), "fixture:nope")["places_gained"])
        with self.assertRaises(Invalid):
            compare(ingest(sample("monthly")), ingest(b), "fixture:alpha")
        with self.assertRaises(Invalid):
            compare(ingest(a), ingest(a), "fixture:alpha")

    def test_forbidden_or_unproven_inputs(self):
        cases = [
            ("extra", lambda d: d.update(owner_id=1234)),
            ("unapproved provider", lambda d: d.update(source="public.thirdparty")),
            ("unknown category", lambda d: d.update(category="other")),
            ("wrong day", lambda d: d.update(end=d["end"] + 1)),
            ("bad ordering", lambda d: d.update(captured_at=d["as_of"] - 1)),
            ("as_of type", lambda d: d.update(as_of="1670000000")),
            ("misleading prefix", lambda d: d["rows"].pop()),
            ("unsupported ties", lambda d: d["rows"][1].update(rank=1)),
            ("bad score order", lambda d: d["rows"][2].update(score="9007199254740993")),
            ("duplicate player", lambda d: d["rows"][2].update(player="fixture:alpha")),
            ("no real ID", lambda d: d["rows"][0].update(player="123456")),
            ("arbitrary fields", lambda d: d["rows"][0].update(contact="anything")),
            ("numeric precision", lambda d: d["rows"][0].update(score=9007199254740993)),
            ("noncanonical zero", lambda d: d["rows"][2].update(score="00")),
            ("oversized", lambda d: d["rows"][0].update(score="9" * 49)),
            ("no booleans as integers", lambda d: d.update(schema=True)),
        ]
        for name, change in cases:
            with self.subTest(case=name):
                d = deepcopy(sample())
                change(d)
                with self.assertRaises(Invalid):
                    ingest(d)


if __name__ == "__main__":
    unittest.main()
