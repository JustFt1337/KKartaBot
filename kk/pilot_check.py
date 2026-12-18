"""Offline preflight. Backup, restore and migrate a disposable copy before deployment."""
import argparse
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from .account_backup import backup, restore, verify
from .account_stats import AccountStats
from .protocol import require
from . import rights, telemetry


def owner_check(c, env, now):
    uid = env.get("KK_W2_OWNER_UID")
    if not uid:
        row = rights.one(c, "SELECT uid FROM users WHERE kkid=?", env.get("KK_OWNER_KKID"))
        require(row, 403, "pilot_owner")
        uid = row["uid"]
    require(telemetry.pilot() and telemetry.permitted(c, uid), 403, "pilot_owner")
    lic = rights.authorize(c, uid, None, now, "stats")
    require(lic["ends"] is None and lic["slots"] == 100, 403, "pilot_license")
    if env["KK_W2_PROFILES"] == "owner-active":
        return
    for pid in env["KK_W2_PROFILES"].split(","):
        require(bool(pid), 403, "pilot_profile")
        rights.authorize(c, uid, pid, now, "stats")


def check(source, destination):
    before = backup(source, destination)
    require(before["schema_versions"][-1] in (4,5,6,7), 503, "unexpected_schema")
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        target = Path(tmp)/"trial.sqlite"
        restore(destination, target)
        db = AccountStats(target)
        with db.tx() as c:
            owner_check(c, os.environ, db.now())
            with closing(sqlite3.connect(destination.resolve().as_uri()+"?mode=ro",uri=True)) as old:
                for table in ("users","licenses","devices","profiles","identities","credentials","appearance"):
                    if table not in before["tables"]:
                        continue
                    query = f"SELECT * FROM {table} ORDER BY rowid"
                    require([tuple(x) for x in c.execute(query)] == old.execute(query).fetchall(),
                            503, "changed_"+table)
        require(verify(target)["schema_versions"] == [2,3,4,5,6,7],503,"schema")
    require(verify(destination)["sha256"] == before["sha256"],503,"backup_changed")
    return dict(sha256=before["sha256"], source_versions=before["schema_versions"],
                restore_verified=True, trial_schema=7, owner_verified=True)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("destination",type=Path)
    args = parser.parse_args()
    print(json.dumps(check(Path(os.environ["KK_DB"]), args.destination)))
