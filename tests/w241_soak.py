"""Accelerated 52h of writes to an isolated local volume. No traffic."""
import tempfile
from pathlib import Path
from tests.test_telemetry import AccountStats, seed, NOW, w, token, batch, opening
from tests.test_overview import full


def run(root):
    now=NOW
    db=AccountStats(root/"soak.sqlite",clock=lambda:now)
    seed(db,1)
    sid=w.write(db,token(0),"sessions",opening())["sid"]
    data=full()
    for seq in range(1,52*60+1):
        now+=60
        d=batch(sid,seq,*[(j,str(10**23+j)) for j in range((seq-1)*60,seq*60,5)])
        data["stock"]["0"*48]=str(10**20+seq)
        d["native"]=data if seq%5==1 else dict(stock=data["stock"])
        w.write(db,token(0),"batches",d)
        if seq%60==0:
            while w.clean(db):
                pass
            with db.tx() as c:
                assert c.execute("SELECT COUNT(*) FROM w_snapshot").fetchone()[0]==3
                if seq//60 in (1,24,48,52):
                    print(seq//60,c.execute("SELECT COUNT(*) FROM w_point").fetchone()[0],
                          c.execute("PRAGMA page_size").fetchone()[0]*c.execute("PRAGMA page_count").fetchone()[0],flush=True)
    now+=31*86400
    while w.clean(db):
        pass
    with db.tx() as c:
        for name in ("point","batch","snapshot","latest","session","hour"):
            assert not c.execute("SELECT COUNT(*) FROM w_"+name).fetchone()[0]
        assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        print("cleanup and integrity OK")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
