"""Loopback only. Three virtual minutes, distributed synthetic IPs, real W2 auth."""
import asyncio
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from aiohttp import web, ClientSession
from kk.accounts import Accounts, issue, hashed
from kk.api import application
from kk.cabinet import install, MemoryMail
from kk.pipeline import Local
from tests.test_telemetry import AccountStats, seed, NOW, w, token, batch, opening
from tests.test_overview import specimen, full


async def run(root, n, heavy, rounds=3, optimized=False):
    now = NOW
    db = AccountStats(root/"load.db",clock=lambda:now)
    seed(db,n)
    ids = [w.write(db,token(i),"sessions",opening(i))["sid"] for i in range(n)]
    with db.tx() as c:
        cookies = [issue(c,f"u{i}","test",NOW)["_cookie"] for i in range(n)]
    accounts = Accounts(db,MemoryMail(),origin="https://lab.invalid")
    app = application(db,Local(),False)
    edge = os.urandom(24).hex()
    install(app,accounts,edge=edge)
    runner = web.AppRunner(app,access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner,"127.0.0.1",0).start()
        url = f"http://127.0.0.1:{runner.addresses[0][1]}/kk/v2/"
        previous = [None]*n
        latency, sent, received = [], 0, 0
        gate = asyncio.Semaphore(6)
        sample = full() if heavy else specimen()
        async with ClientSession(auto_decompress=False,headers={"Accept-Encoding":"identity"}) as http:
            async def post(i,op,d):
                nonlocal sent,received
                headers = {"X-KK-Edge":edge,"X-KK-IP":f"192.0.{i//250}.{1+i%250}","Content-Type":"application/json"}
                if op=="batches":
                    headers["Authorization"]="Bearer "+token(i)
                else:
                    headers.update({"Cookie":"__Host-kk="+cookies[i],"X-CSRF":hashed("csrf:"+cookies[i]),"Origin":accounts.origin})
                data=json.dumps(d,ensure_ascii=False,separators=(",",":")).encode()
                start=time.perf_counter()
                async with http.post(url+op,data=data,headers=headers,allow_redirects=False) as r:
                    raw=await r.read()
                    assert r.status in (200,202),(op,r.status,raw[:64])
                    latency.append(time.perf_counter()-start)
                    sent+=len(data)
                    received+=len(raw)
                    return json.loads(raw)

            async def tick(i,seq):
                async with gate:
                    d=batch(ids[i],seq,*[(j,str(10**25+j)) for j in range((seq-1)*60,seq*60,5)])
                    extra=dict(sample)
                    if seq>1:
                        del extra["gear"]
                        if not heavy:
                            del extra["stock"]
                    if heavy:
                        extra["stock"]=dict(extra["stock"])
                        extra["stock"]["0"*48]=str(10**29+seq)
                    if optimized:
                        from kk.overview import stock_checksum
                        frame = {k:dict(put=v) for k,v in extra.items() if seq==1}
                        if "stock" in extra:
                            items={k:str(v) for k,v in extra["stock"].items()}
                            change = dict(put=items) if seq==1 else dict(base=(seq-1)*60-5,put={"0"*48:items["0"*48]})
                            frame["stock"]=dict(change,checksum=stock_checksum(items))
                        await post(i,"batches",dict(d,sync=frame) if frame else d)
                        p=dict(pid=f"p{i}")
                        # Keep identical preferences/card request counts for the control comparison.
                        await post(i,"preferences",p)
                        if seq%2:
                            await post(i,"latest",dict(**p,view="card"))
                        row=(await post(i,"latest",dict(**p,view="overview",known=previous[i] or {})))["rows"][0]
                        if heavy:
                            assert any(bucket.get("0"*48)==items["0"*48] for bucket in row["stock"]["items"].values())
                            if seq>1:
                                assert len(row["stock"]["items"])==1 and not row["gear"]["items"]
                        previous[i]=row["versions"]
                        return
                    await post(i,"batches",dict(d,native=extra))
                    p=dict(pid=f"p{i}")
                    await post(i,"preferences",p)
                    if seq%2:
                        await post(i,"latest",dict(**p,view="card"))
                    if previous[i]:
                        p["previous"]=previous[i]
                    row=(await post(i,"latest",dict(**p,view="overview")))["rows"][0]
                    if heavy and seq>1:
                        assert row["changes"]["0"*48]=="1"
                    previous[i]=dict(row["stock"],pid=f"p{i}",rev=1,sid=ids[i])
            cpu=time.process_time()
            start=time.perf_counter()
            for seq in range(1,rounds+1):
                now+=60
                await asyncio.gather(*(tick(i,seq) for i in range(n)))
            with db.tx() as c:
                size=c.execute("pragma page_count").fetchone()[0]*c.execute("pragma page_size").fetchone()[0]
                assert c.execute("select count(*) from w_snapshot").fetchone()[0]==n*3
            row=dict(n=n,heavy=heavy,rounds=rounds,http=len(latency),sent=sent,received=received,
                     cpu=round(time.process_time()-cpu,2),wall=round(time.perf_counter()-start,2),
                     p95_ms=round(sorted(latency)[int(.95*len(latency))]*1000,1),
                     sqlite=size,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            now+=31*86400
            while w.clean(db):
                pass
            with db.tx() as c:
                assert not c.execute("select count(*) from w_snapshot").fetchone()[0]
                assert c.execute("pragma integrity_check").fetchone()[0]=="ok"
            print(json.dumps(row),flush=True)
    finally:
        await runner.cleanup()


if __name__=="__main__":
    if len(sys.argv)>1:
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ,KK_MODE="local",KK_W2_LAB="1"):
            asyncio.run(run(Path(root),int(sys.argv[1]),bool(int(sys.argv[2])),optimized="--sync" in sys.argv))
    else:
        for n in (10,100,500,1000):
            for m in (0,1):
                subprocess.run([sys.executable,"-m","tests.w241_load",str(n),str(m)],check=True)
