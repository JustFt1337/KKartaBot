"""Local sequential comparison, one packet/profile/minute. Each trial runs in a fresh process."""
import json, resource, sys, tempfile, subprocess, time
from pathlib import Path
from tests.test_telemetry import AccountStats, seed, NOW, w, token, batch, opening
from tests.test_overview import specimen


def run(n, native):
    with tempfile.TemporaryDirectory() as tmp:
        now=NOW
        db=AccountStats(Path(tmp)/"load.db",clock=lambda:now)
        seed(db,n)
        ids=[w.write(db,token(i),"sessions",opening(i))["sid"] for i in range(n)]
        total=0
        cpu=time.process_time()
        for seq in range(1,4):
            now+=60
            for i,sid in enumerate(ids):
                d=batch(sid,seq,*[(j,str(10**18+j)) for j in range((seq-1)*60,seq*60,5)])
                if native:
                    extra=specimen()
                    if seq>1:
                        del extra["stock"],extra["gear"]
                    extra["overview"]["nectar"]["Comforting"]-=seq*60
                    d["native"]=extra
                total+=len(json.dumps(d,separators=(",",":")).encode())
                w.write(db,token(i),"batches",d)
        cpu=round(time.process_time()-cpu,3)
        def size():
            with db.tx() as c:
                return c.execute("PRAGMA page_size").fetchone()[0]*c.execute("PRAGMA page_count").fetchone()[0]
        record=dict(n=n,native=native,body_bytes=total,cpu_seconds=cpu,sqlite_bytes=size(),
                    peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        now+=31*86400
        while w.clean(db):
            pass
        with db.tx() as c:
            for table in ("snapshot","latest","point","hour","batch","session"):
                assert not c.execute("SELECT count(*) FROM w_"+table).fetchone()[0]
        print(json.dumps(dict(**record,after_cleanup_bytes=size())))


if __name__=="__main__":
    if len(sys.argv)>1:
        run(int(sys.argv[1]),bool(int(sys.argv[2])))
    else:
        for n in (10,100,500,1000):
            for m in (0,1):
                subprocess.run([sys.executable,"-m","tests.w24_load",str(n),str(m)],check=True)
