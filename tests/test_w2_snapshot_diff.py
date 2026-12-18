from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import unittest

from kk.snapshot_diff import Incomparable, Scope, compare, from_page


NOW = 1_800_000_100
SCOPE = Scope("lab","owner-a","profile-a","w2-lab-synthetic")


def row(at=NOW-50, items=None, **extra):
    r = dict(pid=SCOPE.profile, kind="inventory", at=at, sid="a"*32,
             items={"1":0} if items is None else items, expires=NOW+3000)
    return dict(r, **extra)


def page(*rows, rev=3, cursor=None):
    return dict(rows=list(rows), rev=rev, next_cursor=cursor)


def snap(*rows, scope=SCOPE, kind="inventory", rev=3):
    return from_page(page(*rows, rev=rev), scope=scope, kind=kind, now=NOW)


def diff(a,b, **kw):
    return compare(a,b,**dict(dict(current_scope=SCOPE, current_rev=3, now=NOW),**kw))


class W2SnapshotDiff(unittest.TestCase):
    def test_exact_zero_absent_and_negative_delta(self):
        a = snap(row(items={"1":0,"2":8,"3":2,"11":0}))
        b = snap(row(NOW,{"1":0,"2":3,"4":0,"11":7},sid="b"*32))
        out = diff(a,b)
        self.assertFalse(out["same_session"])
        self.assertEqual(out["coverage"],"explicit-keys-only")
        self.assertEqual([x["id"] for x in out["rows"]], ["1","2","3","4","11"])
        self.assertEqual([x["delta"] for x in out["rows"]], [0,-5,None,None,7])
        self.assertEqual(out["rows"][2]["status"],"not-observed-after")
        self.assertEqual(out["rows"][3],dict(id="4",before=None,after=0,delta=None,status="not-observed-before"))

    def test_page_missing_vs_empty_and_nonmutating(self):
        p = page(row(items={}))
        stored = from_page(p,scope=SCOPE,kind="inventory",now=NOW)
        p["rows"][0]["items"]["1"] = 9
        self.assertEqual(stored.items, ())
        with self.assertRaises(Incomparable):
            from_page(page(cursor=1),scope=SCOPE,kind="inventory",now=NOW)
        with self.assertRaises(Incomparable):
            snap(row(kind="collections"))
        self.assertEqual(snap(row(), row(kind="collections"), kind="collections").kind, "collections")

    def test_scope_rev_expiry_order(self):
        a = snap(row())
        b = snap(row(NOW))
        for kw in (dict(current_rev=4),dict(now=b.expires),
                   dict(current_scope=replace(SCOPE,owner="other"))):
            with self.subTest(kw=kw), self.assertRaises(Incomparable):
                diff(a,b,**kw)
        for other in (snap(row(NOW),scope=replace(SCOPE,owner="other")),
                      snap(row(NOW),scope=replace(SCOPE,origin="w2-owner-read")),
                      snap(row(NOW),scope=replace(SCOPE,installation="other")),
                      snap(row(NOW),rev=4),snap(row(NOW,kind="collections"),kind="collections"),
                      snap(row()),snap(row(NOW-51))):
            with self.subTest(other=other), self.assertRaises(Incomparable):
                diff(a,other)

    def test_exact_wire_constraints(self):
        cases = [row(kind="hive"),row(pid="other"),row(sid="not-a-sid"),row(expires=NOW),
                 row(NOW+121),row(NOW+1,expires=NOW+1),row(items={"01":1}),row(items={"1000000":1}),
                 row(items={"0":0}),row(items={"-1":0}),row(items={"1":-2}),
                 row(items={"1":True}),row(items={"1":2**53}),row(items={"1":None}),
                 row(items={str(i):i for i in range(1,130)}),row(untrusted=True)]
        for bad in cases:
            with self.subTest(case=repr(bad)[:175]), self.assertRaises(Incomparable):
                snap(bad)
        self.assertEqual(snap(row(items={"999999":2**53-1})).items,(("999999",2**53-1),))
        with self.assertRaises(Incomparable):
            snap(row(),row())

    def test_schema_pins_against_baseline(self):
        root = Path(__file__).resolve().parents[1]
        spec = json.loads((root/"docs/W2/Telemetry.openapi.json").read_text())
        obj = spec["components"]["schemas"]["Snapshot"]["properties"]
        self.assertEqual(set(obj["kind"]["enum"]), {"inventory","collections"})
        self.assertEqual(obj["items"]["maxProperties"], 128)
        self.assertEqual(obj["items"]["additionalProperties"]["oneOf"][0]["maximum"], 2**53-1)
        self.assertEqual(obj["items"]["propertyNames"]["pattern"],"^[1-9][0-9]{0,5}$")
        with sqlite3.connect(":memory:") as db:
            db.execute("pragma foreign_keys=on")
            for i in range(1,8):
                db.executescript((root/"kk"/f"{i:03}.sql").read_text())
            cols = db.execute("pragma table_info(w_snapshot)").fetchall()
        self.assertEqual({r[1] for r in cols}, row().keys())
        self.assertEqual([r[1] for r in sorted(cols,key=lambda v:v[5]) if r[5]],["pid","kind"])


if __name__ == "__main__":
    unittest.main()
