"""Independent W4 UTC calendar oracle and coverage checks; no player/source I/O."""
from datetime import datetime, date, time, timedelta, timezone
from itertools import combinations
from pathlib import Path
import sys

sys.path.insert(0,str(Path(sys.argv[1] if len(sys.argv)>1 else "docs/W4/adapter").resolve()))
from contract import FIXTURE, Invalid, ingest, lookup, normalized_window, threshold

UTC=timezone.utc

def ts(d,h):
    return int(datetime.combine(d,time(h),UTC).timestamp())

def run():
    start=date(2019,12,30); checks=0
    for offset in range(3654):
        for hour in (0,5,6,23):
            today=start+timedelta(days=offset)
            prev=today-timedelta(days=hour<6)
            nextday=prev+timedelta(days=1)
            thismonth=prev.replace(day=1)
            nextmonth=(thismonth+timedelta(days=31)).replace(day=1)
            stamp=ts(today,hour)
            assert normalized_window("daily",stamp,6)==(ts(prev,6),ts(nextday,6))
            assert normalized_window("monthly",stamp,6)==(ts(thismonth,6),ts(nextmonth,6))
            checks+=2
    for i in range(1,9):
        for n in range(i+1):
            for subset in combinations(range(1,i+1),n):
                when=1700000000
                rows=[dict(rank=r,player=f"fixture:{r}",score=str(10**47-r)) for r in subset]
                d=dict(schema=1,source=FIXTURE.id,category=FIXTURE.category,period="all-time",start=None,end=None,
                       as_of=when,captured_at=when,depth=i,completeness="partial",rows=rows)
                snap=ingest(d)
                assert threshold(snap) is None
                for r in range(1,i+1):
                    a=lookup(snap,f"fixture:{r}")
                    assert a["status"]==("observed" if r in subset else "unknown")
                    assert a["rank"]==(r if r in subset else None)
                    assert a["score"]==(str(10**47-r) if r in subset else None)
                if subset==tuple(range(1,i+1)):
                    assert threshold(ingest(d|{"completeness":"full-prefix"}))==str(10**47-i)
                else:
                    try:
                        ingest(d|{"completeness":"full-prefix"})
                    except Invalid:
                        pass
                    else:
                        raise AssertionError(subset)
                checks+=1
    print("PASS",checks,"independent W4 calendar and coverage combinations, all fixture data")

if __name__=="__main__":
    run()
