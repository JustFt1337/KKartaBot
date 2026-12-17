"""Isolated account backup/restore tests. Never point these at production."""

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from kk.account_backup import backup, restore, verify
from kk.account_stats import AccountStats
from kk.runtime_lock import acquire_lock
from kk.storage import digest

NOW = 1800000000


def seed(path):
    db = AccountStats(path, clock=lambda: NOW)
    with db.tx() as c:
        c.execute(
            "INSERT INTO users(uid,kkid,username,state,role,created) VALUES('u1',123456789,'tester','active','user',?)",
            (NOW,),
        )
        c.execute("INSERT INTO identities VALUES('u1','email','tester@example.org',?)", (NOW,))
        c.execute("INSERT INTO credentials VALUES('u1','not-a-real-password-hash')")
        c.execute(
            "INSERT INTO web_sessions VALUES('sid','u1',? ,?,?,?)",
            (digest(b"session"), NOW, NOW, NOW + 3600),
        )
        c.execute(
            """INSERT INTO licenses(uid,license_id,status,issued,activated,ends,slots,
            features,source,comment) VALUES('u1','lic','active',?,?,?,3,?,?,?)""",
            (NOW, NOW, NOW + 30 * 86400, '["diagnostics","stats"]', "gift", "Beta Tester"),
        )
        c.execute(
            "INSERT INTO profiles(pid,uid,name,roblox,active,created,assigned) VALUES('p1','u1','Aurora','123',1,?,?)",
            (NOW, NOW),
        )
        c.execute(
            "INSERT INTO devices(did,uid,pid,digest,name,created,expires,generation,profile_rev) VALUES('d1','u1','p1',?,'Beta',?,?,1,1)",
            (digest(b"device-token"), NOW, NOW + 3600),
        )
        c.execute("INSERT INTO badges VALUES('u1','Beta Tester')")
        c.execute(
            """INSERT INTO license_keys(id,digest,mask,days,slots,features,uses,expires,
            revoked,comment,badge,batch) VALUES('k1',?,'KK-…-AAAA',30,3,?,1,?,0,'batch','Beta Tester','b1')""",
            (digest(b"key-material"), '["diagnostics","stats"]', NOW + 3600),
        )
        c.execute("INSERT INTO activations VALUES('k1',?,?)", (digest(b"u1"), NOW))
        c.execute(
            "INSERT INTO audit VALUES('e1','u1','u1','grant','support',?,'{}','h')",
            (NOW,),
        )
        c.execute(
            "INSERT INTO pilot VALUES('p1','u1','binding','d1',1,1,?,?)",
            ('{"upload":true,"auto":false,"alerts":[],"visible":[],"quiet":null,"tz":"UTC","lang":"en"}', NOW),
        )
        c.execute(
            "INSERT INTO latest VALUES('p1',?,'{\"balance\":75}','sent',NULL)",
            (NOW,),
        )
    return db


class BackupRestore(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.db_path = self.root / "account.sqlite"
        self.backup_path = self.root / "backup.sqlite"
        seed(self.db_path)

    def dump(self, path):
        with closing(sqlite3.connect(path)) as c:
            return {
                table: c.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
                for table in (
                    "users",
                    "identities",
                    "credentials",
                    "appearance",
                    "web_sessions",
                    "licenses",
                    "profiles",
                    "devices",
                    "badges",
                    "license_keys",
                    "activations",
                    "audit",
                    "pilot",
                    "latest",
                )
            }

    def test_backup_verify_restore_preserves_rows(self):
        before = self.dump(self.db_path)
        info = backup(self.db_path, self.backup_path)
        self.assertEqual(info["schema_versions"], [2, 3, 4, 5, 6, 7])
        self.assertEqual(info["tables"]["users"], 1)
        self.assertEqual(info["tables"]["devices"], 1)
        self.assertEqual(info["tables"]["audit"], 1)
        if os.name != "nt":
            self.assertEqual(self.backup_path.stat().st_mode & 0o077, 0)
        self.assertEqual(verify(self.backup_path)["sha256"], info["sha256"])

        with closing(sqlite3.connect(self.db_path)) as c:
            c.execute("DELETE FROM badges")
            c.execute("UPDATE users SET username='changed'")
            c.execute("DELETE FROM devices")
            c.commit()
        self.assertNotEqual(self.dump(self.db_path), before)

        lock = acquire_lock(str(self.db_path) + ".lock")
        with self.assertRaises(OSError):
            restore(self.backup_path, self.db_path)
        lock.close()

        restored = restore(self.backup_path, self.db_path)
        self.assertEqual(restored["tables"]["devices"], 1)
        self.assertEqual(self.dump(self.db_path), before)

    def test_online_wal_backup_contains_committed_data(self):
        with closing(sqlite3.connect(self.db_path)) as live:
            live.execute("PRAGMA journal_mode=WAL")
            live.execute("PRAGMA wal_autocheckpoint=0")
            live.execute(
                "INSERT INTO audit VALUES('e2','u1','u1','note','support',?,'{}','h2')",
                (NOW,),
            )
            live.commit()
            info = backup(self.db_path, self.backup_path)
        self.assertEqual(info["tables"]["audit"], 2)
        with closing(sqlite3.connect(self.backup_path)) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM audit").fetchone()[0], 2)

    def test_destination_and_invalid_source_are_rejected(self):
        backup(self.db_path, self.backup_path)
        with self.assertRaises(ValueError):
            backup(self.db_path, self.backup_path)
        bogus = self.root / "bogus.sqlite"
        bogus.write_text("not a database")
        with self.assertRaises(Exception):
            verify(bogus)

    def test_restore_to_new_file(self):
        backup(self.db_path, self.backup_path)
        target = self.root / "restored.sqlite"
        restore(self.backup_path, target)
        self.assertEqual(self.dump(target), self.dump(self.db_path))


if __name__ == "__main__":
    unittest.main()
