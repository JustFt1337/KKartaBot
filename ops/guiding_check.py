"""Offline CLI sharing the owner's Dashboard ranking function."""
import json
import sys
from kk.guiding import ranking
from kk_classic.contract import unique


if __name__=="__main__":
    data=json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"),object_pairs_hook=unique)
    print(json.dumps(ranking(data["roster"],data["amounts"]),indent=2))
