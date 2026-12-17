"""Independent local scheduler review: races, cancellation, clock boundaries; no real transports."""
import asyncio, json, os, tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from kk import telemetry
from kk.account_stats import AccountStats
from kk.pipeline import Local
from kk.telegram_w2_schedule import Scheduler, settings, recover
from kk.storage import quiet
from kk_classic.preview import Result
from tests.test_telemetry import NOW, seed, opening, batch, token

async def run():
    passed=[]
    with patch.dict(os.environ, KK_MODE="local",KK_W2_LAB="1",KK_W25_REPORTS="1"):
      async def scenario(mode):
        with tempfile.TemporaryDirectory() as td:
            now=[NOW]; db=AccountStats(Path(td)/"test",clock=lambda:now[0],w25_lab=True);seed(db,1)
            with db.tx() as c:c.execute("INSERT INTO identities VALUES('u0','telegram','101',?)",(now[0],))
            sub=settings(db,101,"p0",hours=1,rev=0,consent_rev=1,update_id=163)
            now[0]=sub["next_at"]-60
            sid=telemetry.write(db,token(0),"sessions",opening())["sid"];now[0]+=60
            telemetry.write(db,token(0),"batches",batch(sid,1,(0,"12"),(60,"0")))
            sink=Local()
            def render(*_):
                if mode=="stop":
                    settings(db,101,"p0",hours=0,rev=1,consent_rev=1,update_id=164)
                elif mode=="unlink":
                    with db.tx() as c:c.execute("DELETE FROM identities WHERE uid='u0' AND kind='telegram'")
                elif mode=="unpair":
                    with db.tx() as c:c.execute("DELETE FROM devices WHERE did='d0'")
                return Result("synthetic only",None)
            jobs=[Scheduler(db,sink,renderer=render) for _ in range(2)]
            if mode=="parallel":
                await asyncio.gather(jobs[0].step(),jobs[1].step())
                assert sink.count==1
                await jobs[1].step();assert sink.count==1
            else:
                await jobs[0].step();assert sink.count==0
                recover(db);await jobs[1].step();assert sink.count==0
            return
      for mode in ["stop","unlink","unpair","parallel"]:
        await scenario(mode);passed.append(mode)
      def check(iso,period=(75,105),tz="America/New_York"):
        return quiet(dict(quiet=period,tz=tz),int(datetime.fromisoformat(iso).timestamp()))
      assert check("2026-11-01T05:30:00+00:00") and check("2026-11-01T06:30:00+00:00")
      assert not check("2026-11-01T05:45:00+00:00") and not check("2026-11-01T06:45:00+00:00")
      passed.append("repeated-DST-hour-and-exclusive-end")
      assert check("2026-12-17T23:59:59+00:00",(22*60,6*60),"UTC")
      assert check("2026-12-18T00:00:00+00:00",(22*60,6*60),"UTC")
      assert not check("2026-12-18T06:00:00+00:00",(22*60,6*60),"UTC")
      passed.append("midnight-wrapping-quiet-hours")
    print(json.dumps({"passed":len(passed),"checks":passed,"transport":"Local only"},indent=2))
if __name__=="__main__":asyncio.run(run())

