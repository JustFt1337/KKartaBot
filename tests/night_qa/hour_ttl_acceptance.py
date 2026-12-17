"""Retaining an old hourly rollup while changing only its still-retained final edge."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from kk import telemetry as w
from kk.account_stats import AccountStats
from kk.protocol import Error
from tests.test_telemetry import seed,token,opening,batch

H=1_800_000_000
B=H+3600
T0=H-100

def trial(name, *, left, old, arriving, delta, cutoff=H-7):
    with TemporaryDirectory() as td:
        now=[T0]
        db=AccountStats(Path(td)/"test",clock=lambda:now[0])
        seed(db,1)
        send=lambda op,d:w.write(db,token(0),op,d)
        sid=send("sessions",opening())["sid"]
        now[0]=B+60
        send("batches",batch(sid,1,(H-15-T0,"0"),(H+20-T0,"140"),(H+40-T0,"210")))
        send("batches",batch(sid,2,(left-T0,"490")))
        seq=3
        if old is not None:
            send("batches",batch(sid,seq,(old[0]-T0,old[1])));seq+=1
        query=dict(pid="p0",sid=sid,step="hour",**{"from":H,"to":B+3600})
        def hour():
            with db.tx() as c:
                result=w.owner(c,"u0","range",query,now[0])
                return next(r for r in result["rows"] if r["at"]==H)
        before=hour()
        now[0]=cutoff+w.P.detail
        w.clean(db)
        with db.tx() as c:
            assert c.execute("SELECT COUNT(*) FROM w_point WHERE sid=? AND at=?",(sid,H-15)).fetchone()[0]==0
        assert before==hour() and before["covered"]>=40
        may_not_reuse=batch(sid,seq,(cutoff+3660-T0,"1"))
        try:send("batches",may_not_reuse)
        except Error as e:assert e.status==422,(name,e)
        else:raise AssertionError(("unchanged cutoff is strict",name))
        assert hour()==before
        packet=batch(sid,seq,(arriving[0]-T0,arriving[1]))
        assert send("batches",packet)=={"ack":seq,"duplicate":False},name
        assert hour()==before|{"covered":before["covered"]+delta},(name,before,hour())
        assert send("batches",packet)=={"ack":seq,"duplicate":True}
        assert hour()==before|{"covered":before["covered"]+delta}

if __name__=="__main__":
    with patch.dict(os.environ, KK_MODE="local",KK_W2_LAB="1"):
        trial("no-edge-over-60",left=B-6,old=None,arriving=(B+55,"510"),delta=0)
        trial("legitimate-addition",left=B-3,old=None,arriving=(B+55,"510"),delta=3)
        trial("legitimate-removal",left=B-3,old=(B+56,"510"),arriving=(B+55,None),delta=-3)
        trial("later-null-does-not-remove-earlier-edge",left=B-3,old=(B+54,"510"),arriving=(B+55,None),delta=0)
        trial("later-value-does-not-bridge-earlier-null",left=B-3,old=(B+54,None),arriving=(B+55,"510"),delta=0)
    print("PASS 5 TTL edge variants, unchanged intake cutoff, atomicity and exactly preserved older metrics")
