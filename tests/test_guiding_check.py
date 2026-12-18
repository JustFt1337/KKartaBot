import unittest
from ops.guiding_check import ranking


class Guiding(unittest.TestCase):
    def test_exact_conditional(self):
        names=list("FEDCBA")
        values={k:str(2**53+i) for i,k in enumerate(reversed(names))}
        result=ranking(names,values)
        self.assertEqual([x["field"] for x in result],list("ABCDE"))
        self.assertEqual([x["percent"] for x in result],[33,27,20,13,7])
        self.assertEqual(sum(x["weight"] for x in result),15)
        for bad in (dict(values,F=values["E"]),dict(values,B=values["A"]),
                    dict(values,A=1.0),dict(values,G="0"),{}):
            self.assertRaises(ValueError,ranking,names,bad)

    def test_owner_projection_and_consent(self):
        import sqlite3
        from contextlib import closing
        from kk import overview
        from kk.protocol import Error

        names = list("ABCDEF")
        sample = {"roster": names, "amounts": {k:str(i) for i,k in enumerate(names)}}
        with closing(sqlite3.connect(":memory:")) as c:
            c.row_factory = sqlite3.Row
            c.executescript("""
                CREATE TABLE w_session(pid,sid,rev,history,expires);
                INSERT INTO w_session VALUES('p','s',1,1,100);
                CREATE TABLE w_snapshot(pid,kind,at,sid,items,expires,PRIMARY KEY(pid,kind));
            """)
            payload = {"gear":{"fieldPollen":sample}}
            self.assertRaises(Error, overview.store, c, "p", "s", 10, payload, 90)
            overview.store(c, "p", "s", 10, payload, 90, allow_pollen=True)
            prefs = dict(rev=1, stats=True, inventory=True, history=True, bag=True)
            for disabled in (None, "inventory", "history", "bag"):
                row = dict(pid="p", sid="s")
                flags = dict(prefs)
                if disabled:
                    flags[disabled] = False
                self.assertTrue(overview.project(c, "a", row, flags, {"view":"overview"}, 12))
                items = row.get("gear", {}).get("items", {})
                self.assertNotIn("fieldPollen", items)
                if disabled:
                    self.assertNotIn("guiding", items)
                else:
                    self.assertEqual(items["guiding"], ranking(names, sample["amounts"]))
                    overview.compact(row, 1, {})
                    self.assertIn("gear/guiding", row["versions"])
            sample["amounts"]["F"] = sample["amounts"]["E"]
            payload["gear"]["quests"] = {"Polar Bear": 3}
            overview.store(c, "p", "s", 11, payload, 90, allow_pollen=True)
            row = dict(pid="p", sid="s")
            overview.project(c, "a", row, prefs, {"view":"overview"}, 12)
            self.assertEqual(row["gear"]["items"], {"quests":{"Polar Bear":3}})
            sample["amounts"].pop("F")
            self.assertRaises(Error, overview.validate, "gear", {"fieldPollen":sample})
