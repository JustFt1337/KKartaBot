import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from kk import telemetry as w
from kk.account_stats import AccountStats
from kk.account_backup import backup, restore
from kk.rights import digest
from kk.protocol import Error
from kk.telemetry_classic import window
from kk_classic.render import render

NOW = 1800000000 - 10


def token(i):
    return f"kkd_{i:043d}"


def prefs(pid="p0", rev=0, **changes):
    return dict(pid=pid, rev=rev, **(dict.fromkeys(w.FLAGS, True) | changes))


def seed(db, n):
    now = db.now()
    with db.tx() as c:
        for i in range(n):
            uid, pid, did = f"u{i}", f"p{i}", f"d{i}"
            c.execute(
                "INSERT INTO users(uid,kkid,username,state,role,created) VALUES(?,?,?,'active','user',?)",
                (uid, 1000 + i, uid, now),
            )
            c.execute(
                """INSERT INTO licenses(uid,license_id,status,issued,activated,ends,slots,features,source,comment)
            VALUES(?,?,'active',?,?,?,3,'["stats","diagnostics"]','gift','test')""",
                (uid, uid, now, now, now + 86400 * 40),
            )
            c.execute(
                "INSERT INTO profiles(pid,uid,name,active,created,assigned) VALUES(?,?,?,1,?,?)",
                (pid, uid, pid, now, now),
            )
            c.execute(
                "INSERT INTO devices(did,uid,pid,digest,name,created,expires,generation,profile_rev) VALUES(?,?,?,?,'lab',?,?,1,1)",
                (did, uid, pid, digest(token(i)), now, now + 86400 * 30),
            )
            c.execute("INSERT INTO w_scope VALUES(?,1,1)", (did,))
            w.owner(c, uid, "consent", prefs(pid), now)


def opening(i=0, history=True):
    return dict(schema=1, rev=1, run=f"{i:032x}", history=history, bag=True)


def batch(sid, seq, *points):
    return dict(
        schema=1,
        rev=1,
        sid=sid,
        seq=seq,
        points=[dict(t=t, honey=h) for t, h in points],
    )


class Telemetry(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now = NOW
        self.db = AccountStats(Path(tmp.name) / "lab", clock=lambda: self.now)
        seed(self.db, 2)
        self.sid = self.send("sessions", opening())["sid"]

    def send(self, op, d, i=0):
        return w.write(self.db, token(i), op, d)

    def read(self, op, **d):
        with self.db.tx() as c:
            return w.owner(c, "u0", op, {"pid": "p0", **d}, self.now)

    def series(self, step):
        return self.read(
            "range", step=step, sid=self.sid, **{"from": NOW - 3600, "to": NOW + 3600}
        )["rows"]

    def test_isolation_and_revoke(self):
        d = batch(self.sid, 1, (0, "0"))
        self.assertRaises(Error, self.send, "batches", d, 1)
        self.assertRaises(Error, self.read, "latest", pid="p1")
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO devices SELECT 'other',uid,pid,?,name,created,seen,expires,generation,profile_rev FROM devices WHERE did='d0'",
                (digest(token(2)),),
            )
        with self.db.tx() as c:
            c.execute("INSERT INTO w_scope VALUES('other',1,1)")
        self.assertRaises(Error, self.send, "batches", d, 2)
        self.send("batches", d)
        with self.db.tx() as c:
            c.execute("DELETE FROM devices WHERE did='d0'")
        self.assertRaises(Error, self.send, "batches", d)
        self.assertIsNotNone(self.read("sessions-list")["rows"][0]["ended"])

    def test_late_classic(self):
        huge = 10**24
        self.now += 100
        late = batch(self.sid, 2, (20, str(huge - 1)))
        self.send("batches", late)
        self.send(
            "batches", batch(self.sid, 1, (0, str(huge)), (5, None), (10, str(huge)))
        )
        self.assertTrue(self.send("batches", late)["duplicate"])
        self.assertRaises(Error, self.send, "batches", batch(self.sid, 2, (20, "4")))
        self.assertEqual([x["covered"] for x in self.series("hour")], [0, 10])
        latest = self.read("latest")["rows"][0]
        self.assertEqual(latest["session"]["honey_hour"], "-180")
        with self.db.tx() as c:
            s = dict(c.execute("SELECT * FROM w_session").fetchone())
        v = window(self.series("raw"), s, NOW, NOW + 20)
        self.assertEqual((v["session_hourly"], v["coverage"]), (-180, 0.5))
        self.assertTrue(render(v).startswith(b"\x89PNG"))

    def test_ttl_backup(self):
        self.send(
            "batches",
            batch(self.sid, 1, (0, "0"), (20, "5"))
            | dict(snapshot=dict(kind="inventory", items={"1": 0})),
        )
        self.send("incidents", dict(schema=1, rev=1, id="f" * 32, reason="kick"))
        path = self.db.path
        backup(path, path.with_name("copy"))
        restore(path.with_name("copy"), path.with_name("restored"))
        with AccountStats(path.with_name("restored"), clock=lambda: NOW).tx() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM w_point").fetchone()[0], 2)
        self.now += w.P.detail + 100
        self.assertFalse(self.series("raw"))
        self.assertEqual([x["covered"] for x in self.series("hour")], [10, 10])
        self.assertTrue(self.read("reports")["rows"])
        self.now += w.P.sessions
        w.clean(self.db)
        self.assertFalse(self.read("reports")["rows"])
        self.assertFalse(self.read("snapshots")["rows"])
        self.assertFalse(self.read("sessions-list")["rows"])

    def test_consent_end(self):
        self.assertEqual(self.send("sessions", opening())["sid"], self.sid)
        for _ in range(2):
            self.send("end", dict(schema=1, rev=1, sid=self.sid))
        self.assertRaises(Error, self.send, "batches", batch(self.sid, 1, (0, "1")))
        self.read("consent", **prefs(rev=1, history=False))
        self.assertRaises(Error, self.send, "sessions", opening(3))
        self.read("erase", rev=2)
        self.assertFalse(self.read("sessions-list")["rows"])
        self.assertEqual(self.read("preferences")["rev"], 3)

    def test_validation_and_atomicity(self):
        for value in (True, 1.3, "-1", "1e2", "0" * 40, {}):
            self.assertRaises(
                Error, self.send, "batches", batch(self.sid, 1, (0, "1"), (5, value))
            )
        self.assertFalse(self.series("raw"))
        self.assertRaises(
            Error, self.send, "batches", batch(self.sid, 1, (0, "1")) | dict(uid="u1")
        )
        with patch.dict(os.environ, KK_MODE="production", KK_W2_LAB="1"):
            self.assertFalse(w.enabled())
        with patch("shutil.disk_usage") as disk:
            disk.return_value.free = 0
            self.assertRaises(
                Error, self.send, "batches", batch(self.sid, 1, (0, None))
            )

    def test_latest_only(self):
        sid = self.send("sessions", opening(2, False))["sid"]
        self.send("batches", batch(sid, 1, (0, "0")))
        self.assertEqual(self.read("latest")["rows"][0]["honey"], "0")
        with self.db.tx() as c:
            self.assertFalse(c.execute("SELECT * FROM w_point").fetchall())
        self.now += 301
        self.assertFalse(self.read("latest")["rows"])

    def test_paired_scope_and_channel_independence(self):
        from kk.rights import dispatch

        with patch.dict(os.environ, KK_MODE="local", KK_W2_LAB="1"), self.db.tx() as c:
            pair = dispatch(c, None, "pair", {}, self.now)
            code = dict(user_code=pair["user_code"])
            self.assertIn(
                "diagnostics:write",
                dispatch(c, "u0", "pair/inspect", code, self.now)["scopes"],
            )
            dispatch(
                c, "u0", "pair/decision", dict(**code, pid="p0", approve=True), self.now
            )
            issued = dispatch(
                c, None, "pair/poll", dict(device_code=pair["device_code"]), self.now
            )["token"]
            w.ingest(c, issued, "permissions", dict(schema=1), self.now)
            c.execute("UPDATE w_scope SET stats=0")
            self.assertRaises(
                Error, w.ingest, c, issued, "permissions", dict(schema=1), self.now
            )
            self.assertTrue(
                w.ingest(c, issued, "diagnostic-permissions", dict(schema=1), self.now)[
                    "diagnostics"
                ]
            )
            c.execute("UPDATE users SET state='blocked' WHERE uid='u0'")
            self.assertRaises(
                Error,
                w.ingest,
                c,
                issued,
                "diagnostic-permissions",
                dict(schema=1),
                self.now,
            )

    def test_pre007_failure_rolls_back(self):
        import sqlite3
        from kk.accounts import migrate
        from kk.storage import Store

        path = self.db.path.with_name("rollback")
        db = Store(path, [], clock=lambda: NOW)
        original = Path.read_text

        def broken(path, *args, **kwargs):
            body = original(path, *args, **kwargs)
            return body + "\nINVALID SQL;" if path.name == "007.sql" else body

        with patch.object(Path, "read_text", broken):
            self.assertRaises(sqlite3.Error, migrate, db)
        with db.tx() as c:
            self.assertIsNone(
                c.execute(
                    "SELECT name FROM sqlite_master WHERE name='w_session'"
                ).fetchone()
            )
        migrate(db)
        migrate(db)

    def test_openapi_and_partial(self):
        import json
        from jsonschema import Draft202012Validator

        spec = json.loads(
            (Path(__file__).parents[1] / "docs/W2/Telemetry.openapi.json").read_text()
        )
        self.assertEqual(
            set(spec["paths"]), {"/kk/v2/" + op for op in w.DEVICE + w.WEB}
        )
        for item in spec["paths"].values():
            Draft202012Validator.check_schema(
                item["post"]["requestBody"]["content"]["application/json"]["schema"]
            )
        schema = spec["paths"]["/kk/v2/batches"]["post"]["requestBody"]["content"][
            "application/json"
        ]["schema"]
        validator = Draft202012Validator(dict(schema, components=spec["components"]))
        data = batch(self.sid, 1, (0, None), (10, "10"))
        data["points"][-1].update(pollen="150", capacity="100")
        validator.validate(data)
        self.assertFalse(validator.is_valid(data | dict(uid="other")))
        self.send("batches", data)
        latest = self.read("latest")["rows"][0]
        self.assertEqual(latest["bag_percent"], "150")
        self.assertIsNone(latest["session"]["net"])
        self.assertEqual(latest["session"]["coverage"], "0")
        self.now += 200
        self.assertFalse(self.read("latest")["rows"][0]["fresh"])

    def test_late_after_expiry_and_stale_revision(self):
        d = batch(self.sid, 1, (0, "0"))
        self.now += w.P.detail
        self.assertRaises(Error, self.send, "batches", d)
        self.read("consent", **prefs(rev=1, history=False))
        self.assertRaises(
            Error, self.send, "batches", batch(self.sid, 2, (w.P.detail, "10"))
        )
        self.assertRaises(Error, self.read, "consent", **prefs(rev=1))
