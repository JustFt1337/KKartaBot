"""Offline acceptance calculation. Never feeds a dashboard or a telemetry batch."""
import json
import re
import sys
from pathlib import Path
from kk_classic.contract import unique


def ranking(roster, amounts):
    if (type(roster) is not list or not 5 <= len(roster) <= 64
            or not all(type(k) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 '-]{0,63}",k) for k in roster)
            or len(set(roster))!=len(roster) or type(amounts) is not dict or set(amounts)!=set(roster)):
        raise ValueError("Check the independent field list and complete measurements")
    if any(type(n) is not str or not re.fullmatch(r"0|[1-9][0-9]{0,29}",n) for n in amounts.values()):
        raise ValueError("Use exact unsigned decimal strings")
    ordered=sorted(roster,key=lambda k:int(amounts[k]))
    if any(amounts[a]==amounts[b] for a,b in zip(ordered[:5],ordered[1:6])):
        raise ValueError("Ambiguous rank including a possible fifth-place tie")
    return [dict(field=k,weight=5-i,total=15,percent=round(100*(5-i)/15))
            for i,k in enumerate(ordered[:5])]


if __name__=="__main__":
    data=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"),object_pairs_hook=unique)
    print(json.dumps(ranking(data["roster"],data["amounts"]),indent=2))
