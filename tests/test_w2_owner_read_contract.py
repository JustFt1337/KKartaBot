"""Validate each owner-read response on an isolated seeded SQLite, without production or HTTP."""
import json
from pathlib import Path
import tempfile
import unittest

from jsonschema import Draft202012Validator

from kk import telemetry as w
from kk.account_stats import AccountStats
from tests.test_telemetry import NOW, seed, opening, batch, token


class OwnerReadContract(unittest.TestCase):
    def setUp(self):
        spec = Path(__file__).resolve().parents[1] / "docs/W2/OwnerRead.schema.json"
        self.schema = json.loads(spec.read_text())
        self.validators = {
            k:Draft202012Validator({"$defs":self.schema["$defs"], "$ref":"#/$defs/"+k})
            for k in ("latest","sessions-list","range-raw","range-hour","snapshots","reports")
        }
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now = NOW
        self.db = AccountStats(Path(tmp.name) / "owner-read.synthetic",clock=lambda:self.now)
        seed(self.db,1)
        self.sid = w.write(self.db,token(0),"sessions",opening())["sid"]

    def read(self, section, **kw):
        if section.startswith("range-"):
            op,step = section.split("-")
            kw.update(step=step,sid=self.sid,**{"from":NOW-3600,"to":NOW+3600})
        else:
            op = section
        with self.db.tx() as c:
            result = w.owner(c,"u0",op,{"pid":"p0", **kw},self.now)
        self.validators[section].validate(result)
        return result

    def send(self):
        d = batch(self.sid,1,(0,"100000000000000000000"),(10,None),(30,"99999999999999999995"))
        d["points"][-1].update(pollen="0",capacity="10")
        d["snapshot"] = {"kind":"inventory","items":{"1":0,"2":4}}
        w.write(self.db,token(0),"batches",d)
        w.write(self.db,token(0),"incidents",dict(schema=1,rev=1,id="f"*32,reason="unknown"))
        self.now += 30

    def test_projection_shape_empty_and_populated(self):
        Draft202012Validator.check_schema(self.schema)
        for k in self.validators:
            self.read(k)
        self.send()
        for k in self.validators:
            with self.subTest(section=k):
                self.assertGreater(len(self.read(k)["rows"]),0)
        live = self.read("latest")["rows"][0]
        self.assertEqual(live["session"]["net"],"-5")
        self.assertEqual(live["bag_percent"],"0")
        self.assertIs(live["fresh"],True)
        summary = self.read("sessions-list")["rows"][0]
        self.assertIsInstance(summary["high"],int)
        self.assertNotIn("coverage",summary)
        self.assertIn("coverage",live["session"])
        raw = self.read("range-raw")["rows"]
        self.assertIsNone(raw[1]["honey"])
        self.assertEqual(raw[-1]["honey"],"99999999999999999995")
        self.assertTrue(all(r["high"] is None or type(r["high"]) is str
                            for r in self.read("range-hour")["rows"]))
        self.assertEqual(self.read("snapshots")["rows"][0]["items"]["1"],0)

    def test_nullable_and_conditional_live_fields(self):
        self.send()
        with self.db.tx() as c:
            # Exercise declared response shape if related session no longer visible.
            # Only synthetic per-test DB; do not make out-of-band changes in production.
            c.execute("UPDATE w_session SET expires=? WHERE sid=?", (self.now,self.sid))
        latest = self.read("latest")["rows"][0]
        self.assertNotIn("session",latest)
        self.assertNotIn("fresh",latest)

    def test_field_drift_wrong_type_and_mixed_pages_fail(self):
        self.send()
        p = self.read("latest")
        p["rows"][0]["new_private_field"] = "demo"
        self.assertFalse(self.validators["latest"].is_valid(p))
        del p["rows"][0]["new_private_field"]
        p["rows"][0]["pollen"] = 0
        self.assertFalse(self.validators["latest"].is_valid(p))
        self.assertFalse(self.validators["range-hour"].is_valid(self.read("range-raw")))
        p = self.read("latest")
        del p["rows"][0]["fresh"]
        self.assertFalse(self.validators["latest"].is_valid(p))


if __name__ == "__main__":
    unittest.main()
