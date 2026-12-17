"""Independent whole-log reference; isolated pre-clean log exists only inside this experiment."""
from pathlib import Path
from tempfile import TemporaryDirectory
import itertools, json, random
from kk import telemetry as w
from kk.account_stats import AccountStats
from tests.test_telemetry import NOW, seed, opening, batch, token

rng=random.Random(920617)
H=NOW+10; B=H+3600
states=0; cutoffs=set()
for k in range(120):
    cutoff=H+rng.randint(-61,-3); cutoffs.add(cutoff-H)
    old={H-10:'0',H+10:'1'}
    for t in rng.sample(range(B-65,B+70),rng.randint(2,12)):
        old[t]=rng.choice(['0',None,'15','199999999999999999999999999'])
    lower=max(B,cutoff+3661)
    avail=[a for a in range(lower,B+65) if a not in old]
    extra={t:rng.choice(['0',None,'3']) for t in rng.sample(avail,min(len(avail),rng.randint(1,6)))}
    def observed_full_log(dataset):
        pairs=sorted(dataset.items())
        return sum(max(0,min(b,B)-max(a,H)) for (a,x),(b,y) in itertools.pairwise(pairs)
                   if x is not None and y is not None and b-a<=60)
    with TemporaryDirectory() as tmp:
        now=[NOW]; db=AccountStats(Path(tmp)/'lab',clock=lambda:now[0]);seed(db,1)
        send=lambda op,d:w.write(db,token(0),op,d)
        sid=send('sessions',opening())['sid'];now[0]=B+120
        for seq,(at,value) in enumerate(sorted(old.items()),1):
            send('batches',batch(sid,seq,(at-NOW,value)))
        def check(sample):
            global states
            with db.tx() as c:
                value=c.execute('SELECT covered FROM w_hour WHERE sid=? AND at=?',(sid,H)).fetchone()[0]
            assert value==observed_full_log(sample),(k,cutoff-H,value,observed_full_log(sample))
            states+=1
        check(old); now[0]=cutoff+w.P.detail; w.clean(db);check(old)
        seq=len(old)+1
        if extra:
            packet=batch(sid,seq,*[(t-NOW,v) for t,v in sorted(extra.items())])
            send('batches',packet);check(old|extra)
            assert send('batches',packet)['duplicate'];check(old|extra)
print(json.dumps(dict(seed=920617,scenarios=120,checked_hourly_states=states,distinct_cutoffs=len(cutoffs),mismatches=0)))
