"""Offline pilot actions only, no admin HTTP or Telegram route."""

import json
import os
import sqlite3
import sys
from contextlib import closing

from .storage import DEFAULT, digest
from .bootstrap import pilot_config


def backup(src, dst):
    # Logical export, no queue, telemetry, token hashes, consent or latest.
    with closing(sqlite3.connect(f"file:{src}?mode=ro", uri=True)) as c:
        rows = c.execute("SELECT profile,owner,prefs FROM pilot").fetchall()
    data = []
    for pid, uid, prefs in rows:
        p = json.loads(prefs)
        data.append(
            dict(
                profile=pid,
                owner=uid,
                settings=dict(
                    DEFAULT,
                    lang=p["lang"],
                    visible=p["visible"],
                    quiet=p["quiet"],
                    tz=p["tz"],
                ),
            )
        )
    with open(dst, "x") as out:
        json.dump(data, out)


def action(path, pid, cmd):
    with closing(sqlite3.connect(f"file:{path}?mode=rw", uri=True)) as c, c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT prefs,binding FROM pilot WHERE profile=?", (pid,)
        ).fetchone()
        if not row:
            raise SystemExit("Unknown profile")
        if cmd == "revoke":
            c.execute("UPDATE pilot SET enabled=0 WHERE profile=?", (pid,))
            c.execute("DELETE FROM jobs WHERE profile=? AND state!='sending'", (pid,))
            c.execute(
                "UPDATE latest SET status='cancelled' WHERE profile=? AND status='queued'",
                (pid,),
            )
        elif cmd == "enable-local":
            if os.getenv("KK_BOT_TOKEN") or os.getenv("BOT_TOKEN") or row[1] != digest(
                ("local/" + os.environ["KK_TEST_CHAT"]).encode()
            ):
                raise SystemExit("Local only")
            p = json.loads(row[0])
            p.update(upload=True, auto=True)
            c.execute(
                "UPDATE pilot SET prefs=?,rev=rev+1 WHERE profile=?",
                (json.dumps(p), pid),
            )
        elif cmd == "purge":
            for table in ("jobs", "latest", "seen", "pilot"):
                c.execute(f"DELETE FROM {table} WHERE profile=?", (pid,))
        else:
            raise SystemExit("backup FILE | revoke | enable-local | purge")


if __name__ == "__main__":
    os.umask(0o077)
    command = sys.argv[1]
    path = os.getenv("KK_DB", "data/kk.sqlite")
    if command == "backup":
        backup(path, sys.argv[2])
    else:
        profile = os.getenv("KK_PROFILE")
        if not profile:
            profile = pilot_config(os.environ, path, "telegram")["profile"]
        action(path, profile, command)
