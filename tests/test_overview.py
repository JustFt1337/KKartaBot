import tempfile
import unittest
from pathlib import Path
from kk import telemetry as w
from kk.protocol import Error
from tests.test_telemetry import NOW, seed, token, AccountStats, opening, batch, prefs


def specimen():
    data = dict(overview=dict(
        field="Pine Tree Forest",
        nectar=dict(zip(w.overview.NECTAR,[83400,80280,46800,16200,73140])),
        quests={"Polar Bear":1867,"Black Bear 2":721,"Riley Bee":273,"Bucko Bee":50,"Brown Bear":121,"Dapper Bear":20},
        amulets={k:dict(name=k+" Amulet",mods=["+10% Pollen","Passive: Example"]) for k in w.overview.SLOTS},
        blender=dict(name="Enzymes",count=100,start=100,remaining=10800,estimate=64),
        planters=[dict(name=n,field=f,growth=g,nectar=k) for n,f,g,k in [
            ("Red Clay","Mountain Top Field",73,"Invigorating"),("Tacky","Clover Field",91,"Satisfying"),
            ("Hydroponic","Blue Flower Field",48,"Comforting")]],
        shop=[dict(name=n,quality=8000,requirements=[15]) for n in
              ["Thimble","Whistle","Kazoo","Toy Drum","Paper Angel","Snow Tiara"]]),
        stock=dict(Ticket=0,Enzymes=23,Oil=30,BlueExtract=20,RedExtract=123,StarJelly=7))


    data["gear"]={k:data["overview"].pop(k) for k in ("quests","amulets","shop")}
    return data


def full():
    data = specimen()
    data["stock"] = {f"{i:048d}":"9"*30 for i in range(512)}
    gear = data["gear"]
    gear["quests"] = {f"{i:064d}":2147483647 for i in range(48)}
    gear["shop"] = [dict(name="A"*64,quality=10000,eligible=True,nextUpdate=2000000000,
                         requirements=[2147483647]*8) for _ in range(16)]
    gear["amulets"] = {k:dict(name="A"*64,mods=["🐝"*25]*16) for k in w.overview.SLOTS}
    return data


class Overview(unittest.TestCase):
    def test_large(self):
        data = full()
        self.send(1,data)
        before = dict(self.read()[0]["stock"],rev=1,sid=self.sid,pid="p0")
        self.assertEqual(before["items"],data["stock"])
        key = "0"*48
        data["stock"][key]="0"
        data["stock"]["1".zfill(48)] = 32270000000
        self.send(2,data)
        self.assertEqual(self.read()[0]["stock"]["items"]["1".zfill(48)],"32270000000")
        self.assertEqual(self.read(previous=before)[0]["changes"][key],"-"+"9"*30)
        for v in ("-1","01","1e5","1"*31,2**53,False):
            self.assertRaises(Error,self.send,3,dict(stock=dict(Treat=v)))
        self.assertRaises(Error,self.send,3,dict(stock=dict(data["stock"],Treat="0")))

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now=NOW
        self.db=AccountStats(Path(tmp.name)/"test",clock=lambda:self.now)
        seed(self.db,2)
        self.sid=w.write(self.db,token(0),"sessions",opening())["sid"]

    def send(self,seq,native):
        self.now=NOW+seq
        return w.write(self.db,token(0),"batches",dict(batch(self.sid,seq,(seq,"0")),native=native))

    def read(self,view="overview",**kw):
        with self.db.tx() as c:
            return w.owner(c,"u0","latest",dict(pid="p0",view=view,**kw),self.now)["rows"]

    def test_scoped(self):
        self.send(1,specimen())
        self.assertTrue(self.send(1,specimen())["duplicate"])
        self.assertRaises(Error,self.send,1,dict(stock={"Ticket":1}))
        first=self.read()[0]
        self.assertNotIn("stock",self.read("card")[0])
        self.assertEqual(set(self.read("card")[0]["overview"]["items"]),{"field","planters"})
        before=dict(first["stock"],rev=1,sid=self.sid,pid="p0")
        self.send(2,dict(stock=dict(Ticket=2,Enzymes=0,Unknown=20)))
        self.assertEqual(self.read(previous=before)[0]["changes"],dict(Ticket="2",Enzymes="-23"))
        self.assertEqual(self.read(previous=dict(before,pid="p1"))[0]["changes"],{})
        with self.db.tx() as c:
            self.assertEqual(len(w.owner(c,"u0","export",dict(pid="p0",section="snapshots"),self.now)["rows"]),3)
            self.assertFalse(w.owner(c,"u0","snapshots",dict(pid="p0"),self.now)["rows"])
            w.owner(c,"u0","consent",prefs(rev=1,inventory=False),self.now)
        self.assertFalse(self.read())
        self.assertRaises(Error,self.send,3,specimen())
        with self.db.tx() as c:
            w.owner(c,"u0","erase",dict(pid="p0",rev=2),self.now)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM w_snapshot").fetchone()[0],0)

    def test_reject(self):
        for bad in [dict(stock={"Ticket":True}),dict(overview={"nectar":{"Comforting":86401}}),
                    dict(overview={"token":"bad"}),dict(stock={"X"*49:1}),dict(overview={"field":"line\nbreak"})]:
            self.assertRaises(Error,self.send,1,bad)
        self.assertFalse(self.read())
