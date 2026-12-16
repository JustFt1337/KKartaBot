"""One real S1 file upgraded in place. Never use a production database here."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kk.account_stats import AccountStats, configure, import_pilot, snapshot, unlink
from kk.protocol import DEFAULT, Error, decode, wire
from kk.storage import Grant, Store, digest


class AccountStatistics(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "kk.sqlite"
        self.now = 1797452400
        self.raw = wire("partial", self.now, 2)
        self.report = decode(self.raw)
        self.legacy = Grant(
            "pilot-user", "legacy", 99, digest(b"pilot"), self.now + 200, "kkarta_app"
        )
        pilot = Store(self.path, [self.legacy], lambda: self.now)
        pilot.update(self.legacy, 1, dict(DEFAULT, upload=True, auto=True, lang="en"))
        pilot.accept(self.legacy, self.raw, self.report)
        self.db = AccountStats(self.path, lambda: self.now)
        with self.db.tx() as c:
            self.seed(c)

    def seed(self, c):
        for uid, pid, chat in [("u", "p", 99), ("other", "p2", 101)]:
            c.execute(
                """INSERT INTO users(uid,kkid,username,display,state,role,lang,tz,created)
                       VALUES(?,?,?,?,'active','user','ru','UTC',?)""",
                (uid, chat, "user" + uid, uid, self.now),
            )
            c.execute(
                "INSERT INTO identities(uid,kind,value,verified) VALUES(?,'telegram',?,1)",
                (uid, str(chat)),
            )
            c.execute(
                """INSERT INTO licenses(uid,license_id,status,issued,activated,slots,features,source,comment)
                       VALUES(?,?,'active',?,?,1,'["stats"]','manual','')""",
                (uid, uid, self.now, self.now),
            )
            c.execute(
                "INSERT INTO profiles(pid,uid,name,active,created) VALUES(?,?,?,1,?)",
                (pid, uid, pid, self.now),
            )
        c.execute(
            """INSERT INTO devices(did,uid,pid,digest,name,created,expires,generation,profile_rev)
                     VALUES('d','u','p',?,'Karta',?,?,1,1)""",
            (digest(b"token"), self.now, self.now + 3600),
        )

    @patch.dict("os.environ", {"KK_BOT_USERNAME": "KKarta_app"})
    def test_move_preserves_preferences_and_snapshot_only(self):
        with self.assertRaises(Error):
            self.db.token("pilot")
        with self.assertRaises(Error):
            Store(self.path, [self.legacy])
        with self.db.tx() as c:
            self.assertFalse(c.execute("SELECT 1 FROM jobs").fetchone())
            with self.assertRaises(Error):
                import_pilot(c, "other", "p2", self.now, "legacy")
            last = import_pilot(c, "u", "p", self.now, "legacy")
            self.assertEqual(last["summary"], self.report[-1])
            self.assertEqual(last["lang"], "en")
            self.assertTrue(last["auto"])
            self.assertFalse(
                c.execute("SELECT 1 FROM pilot WHERE profile='legacy'").fetchone()
            )
        db = AccountStats(self.path, lambda: self.now)
        with db.tx() as c:
            self.assertEqual(last, snapshot(c, "u", "p", self.now))
            self.assertFalse(c.execute("PRAGMA foreign_key_check").fetchall())

    def submit(self, auto=True):
        with self.db.tx() as c:
            configure(c, "u", "p", self.now, True, auto)
        return self.db.accept(self.db.token("token"), self.raw, self.report)

    def test_web_only_and_isolation(self):
        with self.db.tx() as c:
            c.execute("DELETE FROM identities WHERE uid='u' AND kind='telegram'")
        self.assertEqual(self.submit(False), "suppressed")
        with self.db.tx() as c:
            self.assertEqual(
                snapshot(c, "u", "p", self.now)["summary"], self.report[-1]
            )
            with self.assertRaises(Error):
                snapshot(c, "other", "p", self.now)
            self.assertFalse(c.execute("SELECT 1 FROM jobs").fetchone())

    def test_revoke_after_render_preserves_latest(self):
        self.assertEqual(self.submit(), "queued")
        job = self.db.take()[0]
        with self.db.tx() as c:
            c.execute("DELETE FROM devices WHERE uid='u'")
            last = snapshot(c, "u", "p", self.now)
            self.assertEqual(last["summary"], self.report[-1])
            self.assertEqual(last["status"], "cancelled")
        self.assertIsNone(self.db.take(job["id"]))

    def test_unlink_before_retry(self):
        self.submit()
        job = self.db.take()[0]
        self.assertEqual(self.db.take(job["id"])[1].chat, 99)
        self.db.complete(job["id"], "failed", delay=2)
        with self.db.tx() as c:
            unlink(c, "u")
        self.now += 3
        self.assertIsNone(self.db.take())

    def test_license_loss_after_render(self):
        self.submit()
        job = self.db.take()[0]
        with self.db.tx() as c:
            c.execute("UPDATE licenses SET features='[]' WHERE uid='u'")
            with self.assertRaises(Error):
                snapshot(c, "u", "p", self.now)
        self.assertIsNone(self.db.take(job["id"]))

    def test_generation_change_cancels_pending_job(self):
        self.assertEqual(self.submit(), "queued")
        with self.db.tx() as c:
            c.execute(
                "UPDATE licenses SET generation=generation+1 WHERE uid='u'"
            )
            self.db.clean(c)
            self.assertFalse(c.execute("SELECT 1 FROM jobs").fetchone())

    def test_expiry_cancels_delayed_job(self):
        self.submit()
        with self.db.tx() as c:
            c.execute("UPDATE licenses SET ends=? WHERE uid='u'", (self.now + 1,))
            c.execute("UPDATE jobs SET due=?", (self.now + 120,))
        self.now += 2
        self.assertIsNone(self.db.take())
        with self.db.tx() as c:
            self.assertFalse(c.execute("SELECT 1 FROM jobs").fetchone())
            self.assertEqual(
                c.execute("SELECT status FROM latest WHERE profile='p'").fetchone()[0],
                "cancelled",
            )
