"""Owner-managed Lua releases. Never execute uploaded code on the server."""

import hashlib
import json
import re
import secrets
from contextlib import closing

from .protocol import require

MAX_BYTES = 2 * 1024 * 1024
MAX_BODY = 3 * MAX_BYTES


def install(db):
    with db.tx() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS lua_releases(
            id TEXT PRIMARY KEY, label TEXT NOT NULL, body BLOB NOT NULL,
            revision TEXT NOT NULL, updated INTEGER NOT NULL)""")


def read(db, key):
    with closing(db.connect()) as c:
        row = c.execute("SELECT body FROM lua_releases WHERE id=?", (key,)).fetchone()
        require(row, 404, "missing")
        return row[0]


def manage(accounts, c, u, op, d, now, session, proof):
    uid = u["uid"]
    require(session and u["state"] == "active" and u["role"] == "owner", 403, "denied")
    if op == "scripts/write":
        require(proof and proof[0] == uid and proof[1], 401, "unauthorized")
        require(d.get("confirm") is True, 403, "confirm")
        accounts.factor(c, uid, d, now)
        action = d["action"]
        require(action in ("create", "replace", "delete"))
        key = secrets.token_hex(16) if action == "create" else d["id"]
        require(isinstance(key, str) and re.fullmatch("[a-f0-9]{32}", key))
        if action != "create":
            row = c.execute("SELECT revision FROM lua_releases WHERE id=?", (key,)).fetchone()
            require(row and row[0] == d["revision"], 409, "stale")
        if action == "delete":
            c.execute("DELETE FROM lua_releases WHERE id=?", (key,))
            revision = d["revision"]
        else:
            label = d["label"].strip()
            require(0 < len(label) <= 80 and label.isprintable())
            body = d["release"].encode("utf-8")
            require(body.strip() and b"\\0" not in body)
            require(len(body) <= MAX_BYTES, 413, "size")
            revision = secrets.token_hex(16)
            if action == "create":
                require(c.execute("SELECT count(*) FROM lua_releases").fetchone()[0] < 100, 409, "quota")
                c.execute("INSERT INTO lua_releases VALUES(?,?,?,?,?)",
                          (key, label, body, revision, now))
            else:
                c.execute("UPDATE lua_releases SET label=?,body=?,revision=?,updated=? WHERE id=?",
                          (label, body, revision, now, key))
        c.execute("INSERT INTO audit VALUES(?,?,?,?,?,?,?,?)", (
            secrets.token_hex(16), uid, uid, "script_" + action, "release", now,
            json.dumps({"id": key, "revision": revision}),
            hashlib.sha256((action + revision).encode()).hexdigest()))
    return {"items": [dict(row) for row in c.execute(
        "SELECT id,label,revision,length(body) AS bytes FROM lua_releases ORDER BY updated DESC,rowid DESC")]}
