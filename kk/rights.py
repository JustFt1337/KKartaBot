"""Entitlements inside the caller's BEGIN IMMEDIATE. HTTP and Telegram verify
session, step-up, request budgets and administrative MFA before dispatch.
"""

import base64
import hashlib
import json
import re
import secrets

from .protocol import require

DAY = 86400
FEATURES = {"stats", "diagnostics", "dashboard", "cloud_publish", "studio"}
SCOPES = ["settings:read", "stats:write", "alerts:write"]


def ident():
    return secrets.token_hex(16)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def string(d, key, limit=48, default=""):
    value = d.get(key, default)
    require(
        isinstance(value, str)
        and 0 < len(value.strip()) <= limit
        and value.isprintable()
    )
    return value.strip()


def number(d, key, low=0, high=10000, default=None):
    value = d.get(key, default)
    require(type(value) is int and low <= value <= high)
    return value


def features(d):
    values = d.get("features")
    require(
        isinstance(values, list)
        and all(isinstance(v, str) and v in FEATURES for v in values)
    )
    return json.dumps(sorted(set(values)))


def one(c, sql, *params):
    return c.execute(sql, params).fetchone()


def account(c, uid):
    user = one(c, "SELECT * FROM users WHERE uid=?", uid)
    require(user and user["state"] == "active", 403, "inactive")
    return user


def license_info(c, uid, now):
    row = one(
        c,
        "SELECT license_id,status,issued,activated,ends,slots,features,source,rev,generation FROM licenses WHERE uid=?",
        uid,
    )
    if not row:
        return dict(status="none", ends=None, slots=0, features=[], rev=0)
    info = dict(row)
    info["features"] = json.loads(info["features"])
    if info["status"] == "active" and info["ends"] is not None and info["ends"] <= now:
        info["status"] = "expired"
    return info


def authorize(c, uid, pid, now, feature="stats"):
    account(c, uid)
    info = license_info(c, uid, now)
    require(
        info["status"] == "active" and (feature is None or feature in info["features"]),
        403,
        "license",
    )
    if pid is not None:
        require(
            one(
                c, "SELECT 1 FROM profiles WHERE uid=? AND pid=? AND active=1", uid, pid
            ),
            403,
            "profile",
        )
    return info


def revoke_all(c, uid):
    c.execute("DELETE FROM devices WHERE uid=?", (uid,))
    c.execute("DELETE FROM pairs WHERE uid=?", (uid,))


def suspend(c, uid, pid):
    require(
        c.execute(
            "UPDATE profiles SET active=0,assigned=NULL,rev=rev+1 WHERE uid=? AND pid=?",
            (uid, pid),
        ).rowcount,
        404,
        "profile",
    )
    c.execute("DELETE FROM devices WHERE uid=? AND pid=?", (uid, pid))
    c.execute("DELETE FROM pairs WHERE uid=? AND pid=?", (uid, pid))


def revoke(c, uid, did):
    require(
        c.execute("DELETE FROM devices WHERE uid=? AND did=?", (uid, did)).rowcount,
        404,
        "device",
    )


def snapshot(c, uid, now):
    return dict(
        license=license_info(c, uid, now),
        profiles=[
            dict(p)
            for p in c.execute(
                "SELECT pid,name,roblox,active,created,seen FROM profiles WHERE uid=? ORDER BY assigned,pid",
                (uid,),
            )
        ],
        devices=[
            dict(x)
            for x in c.execute(
                "SELECT did,pid,name,created,seen,expires FROM devices WHERE uid=? ORDER BY created DESC",
                (uid,),
            )
        ],
        badges=[
            x[0] for x in c.execute("SELECT badge FROM badges WHERE uid=?", (uid,))
        ],
    )


def profiles(c, uid, op, d, now):
    lic = authorize(c, uid, None, now, None)
    slots = lic["slots"]
    current = {
        x["pid"]: x["active"]
        for x in c.execute("SELECT pid,active FROM profiles WHERE uid=?", (uid,))
    }
    if op == "assign":
        pids = d.get("pids")
        require(
            isinstance(pids, list)
            and all(isinstance(p, str) and p in current for p in pids)
        )
        require(len(set(pids)) == len(pids) <= slots, 409, "limit")
        selected = set(pids)
        for pid, active in current.items():
            if active and pid not in selected:
                suspend(c, uid, pid)
            elif not active and pid in selected:
                c.execute(
                    "UPDATE profiles SET active=1,assigned=?,rev=rev+1 WHERE uid=? AND pid=?",
                    (now, uid, pid),
                )
        return {}
    require(sum(current.values()) < slots, 409, "limit")
    name = string(d, "name")
    roblox = d.get("roblox") or None
    require(
        roblox is None
        or isinstance(roblox, str)
        and re.fullmatch("[1-9][0-9]{0,19}", roblox)
    )
    pid = ident()
    require(
        c.execute(
            "INSERT OR IGNORE INTO profiles(pid,uid,name,roblox,active,created,assigned) VALUES(?,?,?,?,1,?,?)",
            (pid, uid, name, roblox, now, now),
        ).rowcount,
        409,
        "duplicate",
    )
    return {"pid": pid}


def device(c, token, now):
    row = one(
        c,
        """SELECT d.* FROM devices d JOIN licenses l USING(uid)
      JOIN profiles p USING(uid,pid) WHERE d.digest=? AND d.expires>?
      AND (d.seen IS NOT NULL OR d.created>?) AND d.generation=l.generation AND d.profile_rev=p.rev""",
        digest(token),
        now,
        now - 600,
    )
    require(row, 401, "device")
    authorize(c, row["uid"], row["pid"], now, None)
    c.execute("UPDATE devices SET seen=? WHERE did=?", (now, row["did"]))
    c.execute("UPDATE profiles SET seen=? WHERE pid=?", (now, row["pid"]))
    return row


def pairing_code(d):
    code = string(d, "user_code", 16).upper().replace("-", "")
    require(re.fullmatch("[A-Z2-7]{10}", code), 422, "user_code")
    return digest(code)


def pairing(c, uid, op, d, now):
    c.execute("DELETE FROM pairs WHERE expires<=?", (now,))
    c.execute(
        "DELETE FROM devices WHERE expires<=? OR (seen IS NULL AND created<=?)",
        (now, now - 600),
    )
    if op == "pair":
        code = base64.b32encode(secrets.token_bytes(7)).decode()[:10]
        secret = secrets.token_urlsafe(32)
        c.execute(
            "INSERT INTO pairs(secret,code,name,expires,poll) VALUES(?,?,?,?,?)",
            (
                digest(secret),
                digest(code),
                string(d, "name", default="Karta"),
                now + 600,
                now,
            ),
        )
        return dict(user_code=code, device_code=secret, interval=5, expires_in=600)
    if op == "pair/poll":
        secret = digest(string(d, "device_code", 64))
        pair = one(c, "SELECT * FROM pairs WHERE secret=?", secret)
        require(pair, 410, "expired")
        if d.get("cancel") is True:
            c.execute("DELETE FROM pairs WHERE secret=?", (secret,))
            return {"cancelled": True}
        if not pair["uid"]:
            require(pair["poll"] <= now, 429, "wait")
            c.execute("UPDATE pairs SET poll=? WHERE secret=?", (now + 5, secret))
            return {"pending": True}
        uid, pid = pair["uid"], pair["pid"]
        lic = authorize(c, uid, pid, now, None)
        rev = one(c, "SELECT rev FROM profiles WHERE pid=?", pid)[0]
        token = "kkd_" + secrets.token_urlsafe(32)
        c.execute(
            "INSERT INTO devices(did,uid,pid,digest,name,created,expires,generation,profile_rev) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                ident(),
                uid,
                pid,
                digest(token),
                pair["name"],
                now,
                now + 30 * DAY,
                lic["generation"],
                rev,
            ),
        )
        c.execute("DELETE FROM pairs WHERE secret=?", (secret,))
        return {"token": token}
    account(c, uid)
    code = pairing_code(d)
    pair = one(c, "SELECT * FROM pairs WHERE code=? AND uid IS NULL", code)
    require(pair, 410, "expired")
    if op == "pair/inspect":
        lic = authorize(c, uid, None, now, None)
        choices = [
            dict(p)
            for p in c.execute(
                "SELECT pid,name FROM profiles WHERE uid=? AND active=1 ORDER BY assigned,pid",
                (uid,),
            )
        ]
        return dict(
            name=pair["name"],
            scopes=SCOPES if "stats" in lic["features"] else [],
            profiles=choices,
            free=max(0, lic["slots"] - len(choices)),
            features=lic["features"],
            expires=pair["expires"],
        )
    require(op == "pair/decision" and type(d.get("approve")) is bool)
    if d["approve"]:
        require(("new_profile" in d) != ("pid" in d), 422, "select_profile")
        if "new_profile" in d:
            # profiles() recounts assigned seats inside this same write transaction.
            pid = profiles(
                c,
                uid,
                "profiles",
                {"name": d["new_profile"], "roblox": d.get("roblox")},
                now,
            )["pid"]
        else:
            pid = string(d, "pid")
        authorize(c, uid, pid, now, None)
        c.execute(
            "UPDATE pairs SET uid=?,pid=?,name=? WHERE code=?",
            (uid, pid, string(d, "name", default=pair["name"]), code),
        )
    else:
        c.execute("DELETE FROM pairs WHERE code=?", (code,))
    return {}


def key_batch(c, d, now):
    days = number(d, "days", 0, 36500)
    slots = number(d, "slots")
    grants = features(d)
    uses = number(d, "uses", 1, 10000, 1)
    expires = now + number(d, "valid", 1, 36500, 30) * DAY
    comment = string(d, "comment", 200) if d.get("comment") else ""
    keys = []
    for _ in range(number(d, "count", 1, 100, 1)):
        raw = base64.b32encode(secrets.token_bytes(18)).decode()[:28]
        key = "KK-" + "-".join(raw[i : i + 4] for i in range(0, len(raw), 4))
        c.execute(
            "INSERT INTO license_keys(id,digest,mask,days,slots,features,uses,expires,comment) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                ident(),
                digest(key),
                "KK-…-" + key[-4:],
                days,
                slots,
                grants,
                uses,
                expires,
                comment,
            ),
        )
        keys.append(key)
    return {"keys": keys}


def trim(c, uid, slots):
    for row in c.execute(
        "SELECT pid FROM profiles WHERE uid=? AND active=1 ORDER BY assigned,pid LIMIT -1 OFFSET ?",
        (uid, slots),
    ).fetchall():
        suspend(c, uid, row[0])


def issue(c, uid, source, d, now, comment=""):
    ends = now + d["days"] * DAY if d["days"] else None
    old = license_info(c, uid, now)
    if old["status"] == "none":
        c.execute(
            """INSERT INTO licenses(uid,license_id,status,issued,activated,ends,slots,features,source,comment)
          VALUES(?,?,'active',?,?,?,?,?,?,?)""",
            (uid, ident(), now, now, ends, d["slots"], d["features"], source, comment),
        )
    else:
        require(source == "key" and old["status"] != "revoked", 409, "existing_license")
        if old["status"] == "active" and old["source"] != "trial":
            require(
                old["ends"]
                and d["slots"] == old["slots"]
                and json.loads(d["features"]) == old["features"],
                409,
                "different_license",
            )
            if ends:
                ends = old["ends"] + d["days"] * DAY
        reduced = bool(set(old["features"]) - set(json.loads(d["features"])))
        if reduced:
            revoke_all(c, uid)
        trim(c, uid, d["slots"])
        c.execute(
            """UPDATE licenses SET ends=?,slots=?,features=?,source=?,comment=?,
          rev=rev+1,generation=generation+? WHERE uid=?""",
            (ends, d["slots"], d["features"], source, comment, reduced, uid),
        )


def claim(c, uid, now, manual=False):
    policy = one(c, "SELECT * FROM trial_policy")
    require(
        policy and (manual or policy["enabled"] and policy["condition"] != "manual"),
        403,
        "trial_disabled",
    )
    ids = c.execute("SELECT kind,value FROM identities WHERE uid=?", (uid,)).fetchall()
    require(
        manual
        or policy["condition"] != "telegram"
        or any(row[0] == "telegram" for row in ids),
        403,
        "telegram_required",
    )
    for subject in [uid] + [kind + ":" + str(value) for kind, value in ids]:
        require(
            c.execute(
                "INSERT OR IGNORE INTO trial_claims VALUES(?)", (digest(subject),)
            ).rowcount,
            409,
            "trial_used",
        )
    issue(c, uid, "trial", policy, now)


def activate(c, uid, d, now):
    key = one(
        c,
        "SELECT * FROM license_keys WHERE digest=?",
        digest(string(d, "key", 64).upper()),
    )
    require(key, 409, "invalid_key")
    subject = digest(uid)
    if one(c, "SELECT 1 FROM activations WHERE id=? AND subject=?", key["id"], subject):
        return
    used = one(c, "SELECT count(*) FROM activations WHERE id=?", key["id"])[0]
    require(
        not key["revoked"] and key["expires"] > now and used < key["uses"],
        409,
        "invalid_key",
    )
    issue(c, uid, "key", key, now, key["comment"])
    c.execute("INSERT INTO activations VALUES(?,?,?)", (key["id"], subject, now))


def edit_license(c, uid, action, d, now):
    old = license_info(c, uid, now)
    require(number(d, "rev", 0, 2147483647) == old["rev"], 412, "revision")
    if action == "grant":
        source = d.get("source", "manual")
        require(source in ("manual", "gift", "custom"))
        issue(
            c,
            uid,
            source,
            dict(
                days=number(d, "days", 0, 36500),
                slots=number(d, "slots"),
                features=features(d),
            ),
            now,
            string(d, "comment", 200) if d.get("comment") else "",
        )
        return
    require(old["status"] != "none", 404, "license")
    status = "revoked" if old["status"] == "revoked" else "active"
    ends = old["ends"]
    slots = old["slots"]
    grants = json.dumps(old["features"])
    reset = False
    if action == "extend":
        require(status == "active" and ends, 409, "not_extendable")
        ends = max(now, ends) + number(d, "days", 1, 36500) * DAY
    elif action == "revoke":
        status = "revoked"
        reset = True
    elif action == "restore":
        require(status == "revoked", 409, "not_revoked")
        if ends and ends <= now:
            ends = now + number(d, "days", 1, 36500) * DAY
            grants = features(d)
        status = "active"
    elif action == "limit":
        slots = number(d, "slots")
        trim(c, uid, slots)
    elif action == "features":
        grants = features(d)
        reset = bool(set(old["features"]) - set(json.loads(grants)))
    else:
        require(False)
    if reset:
        revoke_all(c, uid)
    c.execute(
        """UPDATE licenses SET status=?,ends=?,slots=?,features=?,rev=rev+1,
      generation=generation+? WHERE uid=?""",
        (status, ends, slots, grants, reset, uid),
    )


def audit_view(c, uid, now):
    return dict(
        license=license_info(c, uid, now),
        **dict(one(c, "SELECT state,role FROM users WHERE uid=?", uid)),
        devices=[
            x[0] for x in c.execute("SELECT did FROM devices WHERE uid=?", (uid,))
        ],
        profiles=[
            x[0]
            for x in c.execute(
                "SELECT pid FROM profiles WHERE uid=? AND active=1", (uid,)
            )
        ],
        badges=[
            digest(x[0])
            for x in c.execute("SELECT badge FROM badges WHERE uid=?", (uid,))
        ],
    )


def admin(c, actor, d, now):
    role = actor["role"]
    action = string(d, "action")
    require(
        role == "owner"
        or one(c, "SELECT 1 FROM permissions WHERE role=? AND action=?", role, action),
        403,
        "permission",
    )
    if action == "search":
        users = []
        for row in c.execute(
            "SELECT uid,username,kkid,state,role FROM users WHERE instr(lower(username),lower(?))>0 LIMIT 20",
            (string(d, "target"),),
        ):
            data = dict(row)
            uid = data.pop("uid")
            if role != "moderator":
                data.update(snapshot(c, uid, now))
            users.append(data)
        return {"users": users}
    if action == "health":
        return {
            "queue": one(c, "SELECT count(*) FROM jobs")[0],
            "accounts": one(c, "SELECT count(*) FROM users")[0],
            "database": one(c, "PRAGMA journal_mode")[0],
            "trial": dict(one(c, "SELECT * FROM trial_policy") or {}),
        }
    if action == "audit":
        return {
            "events": [
                dict(row)
                for row in c.execute(
                    "SELECT actor,subject,action,reason,at,changes FROM audit ORDER BY rowid DESC LIMIT 100"
                )
            ]
        }
    if action == "list_keys":
        keys = []
        for row in c.execute(
            "SELECT id,mask,expires,revoked,uses,days,slots,features,comment FROM license_keys ORDER BY rowid DESC LIMIT 100"
        ):
            details = [
                dict(x)
                for x in c.execute(
                    "SELECT subject,at FROM activations WHERE id=?", (row["id"],)
                )
            ]
            keys.append(dict(row, activated=len(details), history=details))
        return {"keys": keys}
    require(d.get("confirm") is True, 403, "confirm")
    reason = string(d, "reason", 32)
    require(re.fullmatch("[a-z_]{2,32}", reason))
    event = d.get("request_id", ident())
    require(isinstance(event, str) and re.fullmatch("[a-fA-F0-9-]{16,64}", event))
    request_hash = digest(
        actor["uid"]
        + json.dumps(
            {k: v for k, v in d.items() if k not in ("password", "otp", "mfa", "code")},
            sort_keys=True,
        )
    )
    previous = one(c, "SELECT * FROM audit WHERE event=?", event)
    if previous:
        require(previous["request_hash"] == request_hash, 409, "request_id")
        return {"replayed": True, "changes": json.loads(previous["changes"])}
    result = {}
    subject = action
    before = {}
    after = {}
    if action == "keys":
        result = key_batch(c, d, now)
        after = {
            "count": len(result["keys"]),
            "masks": [x[-4:] for x in result["keys"]],
        }
    elif action == "revoke_key":
        subject = string(d, "id")
        require(
            c.execute(
                "UPDATE license_keys SET revoked=1 WHERE id=?", (subject,)
            ).rowcount,
            404,
            "key",
        )
        after = {"revoked": True}
    elif action == "trial":
        require(
            type(d.get("enabled")) is bool
            and d.get("condition") in ("any", "manual", "telegram")
        )
        before = dict(one(c, "SELECT * FROM trial_policy") or {})
        c.execute(
            "INSERT OR REPLACE INTO trial_policy VALUES(1,?,?,?,?,?)",
            (
                d["enabled"],
                number(d, "days", 1, 36500),
                number(d, "slots"),
                features(d),
                d["condition"],
            ),
        )
        after = dict(one(c, "SELECT * FROM trial_policy"))
    else:
        user = one(
            c,
            "SELECT * FROM users WHERE username=? COLLATE NOCASE",
            string(d, "target"),
        )
        require(user, 404, "user")
        uid = user["uid"]
        require(
            uid != actor["uid"]
            and (role == "owner" or user["role"] == "user")
            and user["role"] != "owner",
            403,
            "protected",
        )
        subject = uid
        before = audit_view(c, uid, now)
        if action in ("block", "unblock", "role"):
            require(user["state"] in ("active", "blocked"))
            if action == "role":
                require(
                    role == "owner" and d.get("role") in ("admin", "moderator", "user"),
                    403,
                    "permission",
                )
                c.execute("UPDATE users SET role=? WHERE uid=?", (d["role"], uid))
            else:
                c.execute(
                    "UPDATE users SET state=? WHERE uid=?",
                    ("blocked" if action == "block" else "active", uid),
                )
            c.execute("DELETE FROM web_sessions WHERE uid=?", (uid,))
            c.execute("DELETE FROM challenges WHERE uid=?", (uid,))
            c.execute("DELETE FROM admin_requests WHERE uid=?", (uid,))
            revoke_all(c, uid)
        elif action == "badge":
            c.execute(
                "INSERT OR IGNORE INTO badges VALUES(?,?)", (uid, string(d, "badge"))
            )
        elif action == "unbadge":
            c.execute(
                "DELETE FROM badges WHERE uid=? AND badge=?", (uid, string(d, "badge"))
            )
        elif action == "device":
            revoke(c, uid, string(d, "did"))
        elif action == "suspend":
            suspend(c, uid, string(d, "pid"))
        else:
            account(c, uid)
            if action == "give_trial":
                claim(c, uid, now, True)
            else:
                edit_license(c, uid, action, d, now)
        after = audit_view(c, uid, now)
    c.execute(
        "INSERT INTO audit VALUES(?,?,?,?,?,?,?,?)",
        (
            event,
            actor["uid"],
            subject,
            action,
            reason,
            now,
            json.dumps(dict(before=before, after=after)),
            request_hash,
        ),
    )
    return result


def dispatch(c, uid, op, d, now):
    require(c.in_transaction, 500, "transaction")
    if op in ("pair", "pair/inspect", "pair/decision", "pair/poll"):
        return pairing(c, uid, op, d, now)
    if op in ("device", "device/logout"):
        row = device(c, string(d, "token", 128), now)
        uid = row["uid"]
        if op == "device/logout":
            revoke(c, uid, row["did"])
            return {}
        user = account(c, uid)
        info = snapshot(c, uid, now)
        return dict(
            **{k: user[k] for k in ("username", "display", "kkid", "avatar", "state", "role")},
            license=info["license"],
            badges=info["badges"],
            used=sum(p["active"] for p in info["profiles"]),
            profile=next(p["name"] for p in info["profiles"] if p["pid"] == row["pid"]),
            device=row["name"],
            seen=now,
            expires=row["expires"],
        )
    user = account(c, uid)
    if op == "me":
        return snapshot(c, uid, now)
    if op == "admin":
        return admin(c, user, d, now)
    if op in ("profiles", "assign"):
        return profiles(c, uid, op, d, now)
    if op == "revoke":
        revoke(c, uid, string(d, "did"))
    elif op == "trial":
        claim(c, uid, now)
    elif op == "activate":
        activate(c, uid, d, now)
    else:
        require(False, 404, "route")
    return {}
