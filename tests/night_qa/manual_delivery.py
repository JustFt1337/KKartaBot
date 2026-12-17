"""Independent synthetic W2.5 manual delivery gate regression suite; no network."""
import asyncio, json, os, tempfile
from pathlib import Path
from unittest.mock import patch
from kk import account_stats, telemetry
from kk.account_stats import AccountStats
from kk.pipeline import Local
from kk.telegram_w2 import ManualReports
from kk.protocol import Error
from kk_classic.preview import Result
from tests.test_telemetry import NOW, seed, token, opening, batch, prefs

async def run():
    tests=[]
    with patch.dict(os.environ, KK_MODE="local", KK_W2_LAB="1",KK_W25_REPORTS="1"):
      async def case(label, change):
        with tempfile.TemporaryDirectory() as td:
            now=[NOW]; db=AccountStats(Path(td)/"test",clock=lambda:now[0]); seed(db,1)
            with db.tx() as c: c.execute("INSERT INTO identities VALUES('u0','telegram','101',?)",(now[0],))
            sid=telemetry.write(db,token(0),"sessions",opening())["sid"]
            now[0]+=30;telemetry.write(db,token(0),"batches",batch(sid,1,(0,"11"),(30,"0")))
            sink=Local()
            # Apply a normal owner/system state transition while the local render is running.
            def renderer(*_):
                change(db,now)
                return Result("synthetic QA only",None)
            try: await ManualReports(db,sink,renderer).send(101,"p0",1,100)
            except Error: pass
            else: raise AssertionError(f"{label} should have invalidated the pending delivery")
            assert sink.count==0,label
            tests.append(label)
      def expire(db,n):n[0]+=40*86400
      def history_off(db,n):
        with db.tx() as c:telemetry.owner(c,"u0","consent",prefs(rev=1,history=False),n[0])
      def device_revoked(db,n):
        with db.tx() as c:c.execute("DELETE FROM devices WHERE did='d0'")
      def account_suspended(db,n):
        with db.tx() as c:c.execute("UPDATE users SET state='blocked' WHERE uid='u0'")
      def visibility_change(db,n):
        with db.tx() as c:
            account_stats.configure(c,"u0","p0",n[0],upload=False,auto=False,visible=["bag"])
      for label,cb in [("expiry-during-render",expire),("history-consent-off-during-render",history_off),
          ("device-unpaired-during-render",device_revoked),("account-suspended-during-render",account_suspended),
          ("presentation-revision-during-render",visibility_change)]:
        await case(label,cb)
      with tempfile.TemporaryDirectory() as td:
        now=[NOW]; db=AccountStats(Path(td)/"test",clock=lambda:now[0]); seed(db,1)
        with db.tx() as c:c.execute("INSERT INTO identities VALUES('u0','telegram','101',?)",(now[0],))
        sid=telemetry.write(db,token(0),"sessions",opening())["sid"];now[0]+=20
        telemetry.write(db,token(0),"batches",batch(sid,1,(0,"1"),(20,"5")))
        sink=Local(); services=[ManualReports(db,sink,renderer=lambda *_:Result("synthetic",None)) for _ in range(2)]
        both=await asyncio.gather(*[s.send(101,"p0",1,77) for s in services],return_exceptions=True)
        assert sink.count==1 and sum(isinstance(x,Error) and x.reason=="duplicate" for x in both)==1, repr(both)
        tests.append("parallel-process-equivalent-same-update-one-delivery")
    print(json.dumps({"passed":len(tests),"checks":tests,"data":"in-process synthetic sqlite, dummy renderer and Local sink"},indent=2))
if __name__=="__main__":asyncio.run(run())

