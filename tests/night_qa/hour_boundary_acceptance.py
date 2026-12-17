"""Independent W2 UTC half-open coverage protocol check, using isolated SQLite only."""
import os
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from kk import telemetry as w
from kk.account_stats import AccountStats
from tests.test_telemetry import seed,token,opening,batch

H=1_800_000_000  # exactly one UTC hour boundary
CASES=[
    [(H-60,"0"),(H,"240")],                           # exactly 60; all on left, no made-up right
    [(H-59,"0"),(H+1,"240")],                         # exactly 60; split 59/1
    [(H-59,"0"),(H+2,"240")],                         # 61 creates no coverage
    [(H-10,"40"),(H-1,None),(H+15,"0")],             # null on left after earlier interpolation
    [(H-10,"40"),(H,None),(H+15,"0")],                # boundary-null splits earlier interpolation
    [(H-10,"40"),(H+1,None),(H+15,"0")],              # future-side null splits earlier interpolation
    [(H-93,"1"),(H-59,"0"),(H,"0"),(H+22,"12")],     # zero zero covered, exact zero count retained
    [(H-17,"100"),(H-11,"0"),(H+9,"11"),(H+600,"12")],# long silent interval after crossing
]

def expected(points,h):
    selected=[(t,v) for t,v in points if h<=t<h+3600]
    # Independent per-second set construction, rather than clipping segment lengths.
    observed=set()
    for (a,x),(b,y) in zip(points,points[1:]):
        if 0<b-a<=60 and x is not None and y is not None:
            observed.update(range(a,b))
    known=[(t,v) for t,v in selected if v is not None]
    return (len(selected),len(known),len(observed.intersection(range(h,h+3600))),
            known[0][1] if known else None,known[-1][1] if known else None)

def run():
  n=0
  with TemporaryDirectory() as tmp, patch.dict(os.environ,KK_MODE="local",KK_W2_LAB="1"):
    for gi,points in enumerate(CASES):
        for k,order in enumerate(permutations(list(enumerate(points,1)))):
            now=[H-150]
            db=AccountStats(Path(tmp)/f"{gi}-{k}.sqlite",clock=lambda:now[0])
            seed(db,1)
            sid=w.write(db,token(0),"sessions",opening())["sid"]
            now[0]=H+700
            for seq,(t,v) in order:
                doc=batch(sid,seq,(t-(H-150),v))
                assert w.write(db,token(0),"batches",doc)=={"ack":seq,"duplicate":False}
            with db.tx() as c:
                kwargs=dict(pid="p0",sid=sid,step="hour",**{"from":H-3600,"to":H+3600})
                hours=w.owner(c,"u0","range",kwargs,now[0])["rows"]
                actual={r["at"]:(r["samples"],r["known"],r["covered"],r["first"],r["last"]) for r in hours}
            assert actual=={h:exp for h in (H-3600,H) if (exp:=expected(points,h))[0]},(order,actual)
            assert w.write(db,token(0),"batches",doc)=={"ack":seq,"duplicate":True}
            n+=1
  print(f"PASS {n} W2 arrival orders; exact 60/61s, null left/on/right, real zeros and long gaps")

if __name__=="__main__":
    run()
