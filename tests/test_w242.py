import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from kk import telemetry as w
from kk.account_backup import restore, verify
from kk.protocol import Error
from tests.test_telemetry import NOW, seed, token, AccountStats, opening, batch


class Pilot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = AccountStats(self.root/"source",clock=lambda:NOW)
        seed(self.db,2)
        with self.db.tx() as c:
            c.execute("UPDATE users SET username='JustFt',role='owner' WHERE uid='u0'")
            c.execute("UPDATE licenses SET ends=NULL,slots=100 WHERE uid='u0'")
        env = patch.dict(os.environ, KK_MODE="telegram", KK_W2_PILOT="1",
                         KK_W2_OWNER_UID="u0", KK_W2_PROFILES="p0", KK_W2_LAB="0")
        env.start()
        self.addCleanup(env.stop)

    def test_initial_profile(self):
        with patch.dict(os.environ, KK_W2_OWNER_UID="", KK_OWNER_KKID="1000",
                        KK_W2_PROFILES="owner-active"):
            with self.db.tx() as c:
                self.assertTrue(w.permitted(c,"u0","p0"))
                self.assertFalse(w.permitted(c,"u0","p1"))
                self.assertFalse(w.permitted(c,"u1","p1"))
                c.execute("UPDATE profiles SET active=0 WHERE pid='p0'")
                self.assertFalse(w.permitted(c,"u0","p0"))
            with patch.dict(os.environ,KK_OWNER_KKID="9999"):
                with self.db.tx() as c:
                    self.assertFalse(w.permitted(c,"u0"))

    def test_isolation(self):
        def read(i):
            return w.write(self.db,token(i),"permissions",{"schema":1})
        self.assertTrue(read(0)["stats"])
        self.assertRaises(Error,read,1)
        with self.db.tx() as c:
            self.assertRaises(Error,w.owner,c,"u1","preferences",{"pid":"p1"},NOW)
            cards=w.owner(c,"u0","latest",dict(pids=["p0","p1"]),NOW)["cards"]
            self.assertEqual(cards[0]["rows"],[])
            self.assertIsNone(cards[1])
        for option in (dict(KK_W2_PILOT="0",KK_W2_LAB="1"),dict(KK_W2_OWNER_UID="u1"),
                       dict(KK_W2_PROFILES="p1")):
            with patch.dict(os.environ,**option):
                self.assertRaises(Error,read,0)
        with self.db.tx() as c:
            c.execute("DELETE FROM w_scope WHERE did='d0'")
        self.assertRaises(Error,read,0)

    def test_delta(self):
        def start(i):
            return w.write(self.db,token(0),"sessions",opening(i))["sid"]
        sid=start(1)
        def send(seq,change):
            data=batch(sid,seq,(seq,"1"))
            data["sync"]={"stock":change}
            return w.write(self.db,token(0),"batches",data)
        old={str(i):"9"*30 for i in range(512)}
        new={**old,"1":"0"}
        del new["2"]
        checksum=w.overview.stock_checksum
        first=dict(put=old,checksum=checksum(old))
        self.assertFalse(send(1,first)["duplicate"])
        self.assertTrue(send(1,first)["duplicate"])
        delta=dict(base=1,put={"1":"0"},drop=["2"],checksum=checksum(new))
        for bad in (dict(delta,base=0),dict(delta,checksum=0),dict(delta,drop=["bad"])):
            with self.assertRaises(Error) as err:
                send(2,bad)
            self.assertEqual(err.exception.status,412)
        self.assertFalse(send(2,delta)["duplicate"])
        with self.db.tx() as c:
            def view(known):
                return w.owner(c,"u0","latest",dict(pid="p0",view="overview",known=known),NOW)["rows"][0]
            row=view({})
            self.assertEqual({k:v for b in row["stock"]["items"].values() for k,v in b.items()},new)
            self.assertEqual(view(row["versions"])["stock"]["items"],{})
        sid=start(2)
        with self.assertRaises(Error) as err:
            send(3,dict(delta,base=2))
        self.assertEqual(err.exception.status,412)
        send(3,first)
        send(4,dict(base=3,drop=list(old),checksum=1))

    def test_restore(self):
        path=self.root/"backup.sqlite"
        target=self.root/"copy.sqlite"
        from kk.pilot_check import check
        self.assertTrue(check(self.db.path,path)["restore_verified"])
        restore(path,target)
        self.assertEqual(verify(target)["schema_versions"],[2,3,4,5,6,7])
        db=AccountStats(target,clock=lambda:NOW)
        with db.tx() as c:
            self.assertEqual(tuple(c.execute("SELECT slots,ends FROM licenses WHERE uid='u0'").fetchone()),(100,None))
            self.assertTrue(w.permitted(c,"u0","p0"))
