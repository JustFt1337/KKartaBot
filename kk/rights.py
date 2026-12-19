"""Entitlements inside the caller's BEGIN IMMEDIATE. HTTP and Telegram verify
session, step-up, request budgets and administrative MFA before dispatch.
"""

import base64
import hashlib
import json
import re
import secrets

from .protocol import Error, require

DAY = 86400
FEATURES = {"stats", "diagnostics", "dashboard", "cloud_publish", "studio"}
SCOPES = ["settings:read", "stats:write", "alerts:write"]
# Closed-beta presets are editable templates for the existing license model.
# They do not add a role or an entitlement outside FEATURES.
PRESETS = {
    "beta_tester": dict(
        label="Beta Tester", days=30, slots=3, uses=1, valid=30,
        features=["stats", "diagnostics"], badge="Beta Tester",
    ),
    "standard": dict(
        label="Standard", days=30, slots=1, uses=1, valid=30,
        features=[], badge="",
    ),
    "lifetime": dict(
        label="Lifetime", days=0, slots=1, uses=1, valid=30,
        features=[], badge="",
    ),
    "custom": dict(
        label="Custom", days=30, slots=1, uses=1, valid=30,
        features=[], badge="",
    ),
}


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


def badge(d, key="badge"):
    """Badges are display labels only; they never grant server authority."""
    value = d.get(key, "")
    if value in (None, ""):
        return ""
    require(
        isinstance(value, str)
        and 0 < len(value.strip()) <= 32
        and value.strip().isprintable(),
        422,
        "badge",
    )
    return value.strip()


def one(c, sql, *params):
    return c.execute(sql, params).fetchone()


def account(c, uid):
    user = one(c, "SELECT * FROM users WHERE uid=?", uid)
    require(user and user["state"] == "active", 403, "account_suspended")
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
        info["status"] == "active",
        403,
        {
            "none": "no_license",
            "expired": "license_expired",
            "revoked": "license_revoked",
        }.get(info["status"], "license"),
    )
    require(feature is None or feature in info["features"], 403, "feature")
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


def invalidate(c, uid):
    """End pending approvals and make issued device grants stale without
    deleting their records. The license generation bump invalidates device
    access; keeping the record lets the client report license/problem state
    instead of pretending the device simply vanished.
    """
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


def logical_device(did):
    # A logical group is chosen by its owner. Legacy sessions are singletons.
    return did[:22] if re.fullmatch(r"g[0-9a-f]{20}-[0-9a-f]{24}", did) else did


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
            dict(x, group=logical_device(x["did"]))
            for x in c.execute(
                """SELECT d.did,d.pid,d.name,d.created,d.seen,d.expires
                FROM devices d JOIN licenses l USING(uid) JOIN profiles p USING(uid,pid)
                WHERE d.uid=? AND d.generation=l.generation AND d.profile_rev=p.rev
                ORDER BY d.created DESC""",
                (uid,),
            )
        ],
        badges=[
            x[0] for x in c.execute("SELECT badge FROM badges WHERE uid=?", (uid,))
        ],
    )


def profiles(c, uid, op, d, now):
    if op in ("profiles/edit", "profiles/delete"):
        account(c, uid)
        pid = string(d, "pid", 64)
        row = one(c, "SELECT * FROM profiles WHERE uid=? AND pid=?", uid, pid)
        require(row, 404, "profile")
        if op == "profiles/edit":
            name = string(d, "name", 48) if "name" in d else row["name"]
            if "roblox" in d:
                roblox = d.get("roblox") or None
                require(
                    roblox is None
                    or isinstance(roblox, str)
                    and re.fullmatch("[1-9][0-9]{0,19}", roblox),
                    422,
                    "roblox",
                )
            else:
                roblox = row["roblox"]
            require(
                not one(
                    c,
                    "SELECT 1 FROM profiles WHERE uid=? AND name=? COLLATE NOCASE AND pid<>?",
                    uid,
                    name,
                    pid,
                ),
                409,
                "duplicate",
            )
            if roblox is not None:
                require(
                    not one(
                        c,
                        "SELECT 1 FROM profiles WHERE uid=? AND roblox=? AND pid<>?",
                        uid,
                        roblox,
                        pid,
                    ),
                    409,
                    "duplicate",
                )
            c.execute(
                "UPDATE profiles SET name=?,roblox=? WHERE uid=? AND pid=?",
                (name, roblox, uid, pid),
            )
            return {}
        require(d.get("confirm") is True, 403, "confirm")
        # Never delete a profile while its report is in the external send step.
        require(
            not one(
                c, "SELECT 1 FROM jobs WHERE profile=? AND state='sending'", pid
            ),
            409,
            "sending",
        )
        c.execute("DELETE FROM profiles WHERE uid=? AND pid=?", (uid, pid))
        return {}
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
    token_digest = digest(token)
    row = one(
        c,
        """SELECT d.* FROM devices d JOIN licenses l USING(uid)
      JOIN profiles p USING(uid,pid) WHERE d.digest=? AND d.expires>?
      AND (d.seen IS NOT NULL OR d.created>?) AND d.generation=l.generation AND d.profile_rev=p.rev""",
        token_digest,
        now,
        now - 600,
    )
    if not row:
        known = one(
            c, "SELECT uid,expires,seen,created FROM devices WHERE digest=?", token_digest
        )
        if known and known["expires"] <= now:
            raise Error(401, "device_expired")
        if known:
            account(c, known["uid"])
            info = license_info(c, known["uid"], now)
            require(
                info["status"] == "active",
                403,
                {
                    "none": "no_license",
                    "expired": "license_expired",
                    "revoked": "license_revoked",
                }.get(info["status"], "license"),
            )
        raise Error(401, "device_revoked")
    authorize(c, row["uid"], row["pid"], now, None)
    # Renew only an active, authorized device. Never restore revoked rows.
    c.execute("UPDATE devices SET seen=?, expires=MAX(expires, ?) WHERE did=?",
              (now, now + 30 * DAY, row["did"]))
    c.execute("UPDATE profiles SET seen=? WHERE pid=?", (now, row["pid"]))
    return one(c, "SELECT * FROM devices WHERE did=?", row["did"])


def pairing_code(d):
    code = string(d, "user_code", 16).upper().replace("-", "")
    require(re.fullmatch("[A-Z2-7]{10}", code), 422, "user_code")
    return digest(code)


def native_hint(c, pair):
    row = one(c, "SELECT code FROM challenges WHERE purpose='native' AND secret=?",
              "native:" + pair["secret"])
    return json.loads(row[0]) if row else None


def native_profile(c, uid, hint):
    # Only a selection hint within the authenticated account.
    row = one(c, "SELECT pid,name,active FROM profiles WHERE uid=? AND roblox=?",
              uid, hint["roblox"])
    if row:
        require(row["active"], 409, "profile")
        return dict(row)
    name = hint["username"]
    legacy = one(c, "SELECT pid,name,roblox,active FROM profiles WHERE uid=? AND name=?", uid, name)
    if legacy:
        if not legacy["roblox"] and legacy["active"]:
            return dict(pid=legacy["pid"], name=legacy["name"], bind=True)
        base = name + " · " + hint["roblox"]
        name = base
        index = 1
        while one(c, "SELECT 1 FROM profiles WHERE uid=? AND name=?", uid, name):
            index += 1
            suffix = " #" + str(index)
            name = base[:48-len(suffix)] + suffix
    return dict(name=name)


def pairing(c, uid, op, d, now):
    from .telemetry import permitted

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
        if "roblox" in d:
            rid = string(d, "roblox", 20)
            username = string(d, "username", 20)
            kind = string(d, "kind", 12)
            require(re.fullmatch("[1-9][0-9]{0,19}", rid)
                    and re.fullmatch("[A-Za-z0-9_]+", username)
                    and kind in ("Touch", "Desktop", "Gamepad", "Roblox"), 422, "profile")
            hint = dict(roblox=rid, username=username, kind=kind,
                        display=string(d, "display", 48, username))
            # Same TTL as the pair. No permanent hardware identifier.
            c.execute("INSERT INTO challenges(id,purpose,secret,code,expires) VALUES(?,?,?,?,?)",
                      (ident(), "native", "native:" + digest(secret), json.dumps(hint), now + 600))
        return dict(user_code=code, device_code=secret, interval=5, expires_in=600)
    if op == "pair/poll":
        secret = digest(string(d, "device_code", 64))
        pair = one(c, "SELECT * FROM pairs WHERE secret=?", secret)
        require(pair, 410, "expired")
        if d.get("cancel") is True:
            c.execute("DELETE FROM pairs WHERE secret=?", (secret,))
            c.execute("DELETE FROM challenges WHERE secret=?", ("native:" + secret,))
            return {"cancelled": True}
        if not pair["uid"]:
            require(pair["poll"] <= now, 429, "wait")
            c.execute("UPDATE pairs SET poll=? WHERE secret=?", (now + 5, secret))
            return {"pending": True}
        uid, pid = pair["uid"], pair["pid"]
        lic = authorize(c, uid, pid, now, None)
        rev = one(c, "SELECT rev FROM profiles WHERE pid=?", pid)[0]
        hint = native_hint(c, pair)
        continuation = None
        did, name = ident(), pair["name"]
        if hint:
            require(native_profile(c, uid, hint).get("pid") == pid, 409, "profile")
            group = hint.get("group")
            if group:
                label = one(c, "SELECT name FROM devices WHERE uid=? AND substr(did,1,22)=?",
                            uid, group)
                require(label, 409, "device")
                name = label["name"]
                # Rotate only the session explicitly selected in the browser.
                # Roll back revocation if any part of issuance fails.
                if hint.get("replace"):
                    # Only the explicitly selected active history may continue.
                    # Ordinary logout, expiry and device revocation remain terminal.
                    continuation = one(c, """SELECT s.sid FROM w_session s
                        JOIN devices d ON d.did=s.did AND d.pid=s.pid
                        JOIN w_scope old ON old.did=d.did AND old.stats=1
                        JOIN w_consent p ON p.pid=s.pid AND p.uid=d.uid AND p.rev=s.rev
                        WHERE s.did=? AND s.pid=? AND d.uid=? AND d.profile_rev=?
                        AND d.generation=? AND s.ended IS NULL AND s.expires>?
                        AND p.stats=1 AND p.history=1 AND s.history=1
                        ORDER BY s.started DESC LIMIT 1""",hint["replace"],pid,uid,rev,lic["generation"],now)
                    require(c.execute(
                        "DELETE FROM devices WHERE uid=? AND pid=? AND did=? AND expires>? AND seen IS NOT NULL",
                        (uid, pid, hint["replace"], now),
                    ).rowcount == 1, 409, "device")
            else:
                group = "g" + secrets.token_hex(10) + "-"
            did = group + secrets.token_hex(12)
            c.execute("DELETE FROM challenges WHERE secret=?", ("native:" + secret,))
        token = "kkd_" + secrets.token_urlsafe(32)
        c.execute(
            "INSERT INTO devices(did,uid,pid,digest,name,created,expires,generation,profile_rev) VALUES(?,?,?,?,?,?,?,?,?)",
            (
                did,
                uid,
                pid,
                digest(token),
                name,
                now,
                now + 30 * DAY,
                lic["generation"],
                rev,
            ),
        )
        if permitted(c, uid, pid):
            c.execute(
                """INSERT INTO w_scope SELECT d.did,p.stats,p.diagnostics
                FROM devices d CROSS JOIN w_pair p WHERE d.digest=? AND p.secret=?""",
                (digest(token), secret),
            )
            if continuation and one(c,"SELECT 1 FROM w_scope WHERE did=? AND stats=1",did):
                c.execute("UPDATE w_session SET did=?,ended=NULL WHERE sid=? AND pid=? AND did=?",
                          (did,continuation[0],pid,hint["replace"]))
        c.execute("DELETE FROM pairs WHERE secret=?", (secret,))
        return {"token": token}
    account(c, uid)
    code = pairing_code(d)
    pair = one(c, "SELECT * FROM pairs WHERE code=? AND uid IS NULL", code)
    require(pair, 410, "expired")
    hint = native_hint(c, pair)
    if op == "pair/inspect":
        lic = authorize(c, uid, None, now, None)
        choices = [
            dict(p)
            for p in c.execute(
                "SELECT pid,name FROM profiles WHERE uid=? AND active=1 ORDER BY assigned,pid",
                (uid,),
            )
        ]
        target = native_profile(c, uid, hint) if hint else None
        groups, replacements = {}, {}
        if hint:
            for row in c.execute("SELECT did,name,pid,seen FROM devices WHERE uid=? AND expires>? ORDER BY seen DESC", (uid, now)):
                key = logical_device(row["did"])
                if key != row["did"]:
                    groups[key] = row["name"]
                    if row["pid"] == target.get("pid") and row["seen"] is not None:
                        replacements[row["did"]] = dict(name=row["name"], seen=row["seen"])
        return dict(
            native=hint,
            groups=groups,
            replacements=replacements,
            target=target,
            name=pair["name"],
            scopes=(SCOPES if "stats" in lic["features"] else [])
            + (["diagnostics:write"] if permitted(c, uid) and "diagnostics" in lic["features"] else []),
            profiles=choices,
            free=max(0, lic["slots"] - len(choices)),
            features=lic["features"],
            expires=pair["expires"],
        )
    require(op == "pair/decision" and type(d.get("approve")) is bool)
    if d["approve"]:
        if hint:
            target = native_profile(c, uid, hint)
            require(d.get("target") == target["name"], 409, "profile")
            if d.get("replace"):
                did = string(d, "replace", 46)
                require(not d.get("group") and logical_device(did) != did and one(c,
                        "SELECT 1 FROM devices WHERE uid=? AND pid=? AND did=? AND expires>? AND seen IS NOT NULL",
                        uid, target.get("pid"), did, now), 409, "device")
                hint["replace"] = did
                hint["group"] = logical_device(did)
            elif d.get("group"):
                key = string(d, "group", 22)
                require(re.fullmatch(r"g[0-9a-f]{20}-", key) and one(c,
                        "SELECT 1 FROM devices WHERE uid=? AND substr(did,1,22)=? AND expires>?",
                        uid, key, now), 409, "device")
                hint["group"] = key
            if "group" in hint:
                c.execute("UPDATE challenges SET code=? WHERE secret=?",
                          (json.dumps(hint), "native:" + pair["secret"]))
            if target.get("bind"):
                require(d.get("bind") == target["pid"], 409, "profile")
                c.execute("UPDATE profiles SET roblox=? WHERE uid=? AND pid=? AND roblox IS NULL",
                          (hint["roblox"], uid, target["pid"]))
            d = ({"pid": target["pid"]} if "pid" in target else
                 {"new_profile": target["name"], "roblox": hint["roblox"]})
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
        grant = authorize(c, uid, pid, now, None)
        if permitted(c, uid, pid):
            c.execute(
                "INSERT INTO w_pair SELECT secret,?,? FROM pairs WHERE code=?",
                ("stats" in grant["features"], "diagnostics" in grant["features"], code),
            )
        c.execute(
            "UPDATE pairs SET uid=?,pid=?,name=? WHERE code=?",
            (uid, pid, string(d, "name", default=pair["name"]), code),
        )
    else:
        c.execute("DELETE FROM pairs WHERE code=?", (code,))
        c.execute("DELETE FROM challenges WHERE secret=?", ("native:" + pair["secret"],))
    return {}


def key_batch(c, d, now):
    days = number(d, "days", 0, 36500)
    slots = number(d, "slots")
    grants = features(d)
    uses = number(d, "uses", 1, 10000, 1)
    valid = number(d, "valid", 1, 36500, 30)
    expires = now + valid * DAY
    comment = string(d, "comment", 200) if d.get("comment") else ""
    marks = badge(d)
    batch = ident()
    keys = []
    for _ in range(number(d, "count", 1, 100, 1)):
        raw = base64.b32encode(secrets.token_bytes(18)).decode()[:28]
        key = "KK-" + "-".join(raw[i : i + 4] for i in range(0, len(raw), 4))
        c.execute(
            """INSERT INTO license_keys(id,digest,mask,days,slots,features,uses,expires,
            comment,badge,batch) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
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
                marks,
                batch,
            ),
        )
        keys.append(key)
    return {
        "keys": keys,
        "batch": batch,
        "badge": marks,
        "days": days,
        "slots": slots,
        "uses": uses,
        "features": json.loads(grants),
        "valid": valid,
        "comment": comment,
    }


def trim(c, uid, slots):
    for row in c.execute(
        "SELECT pid FROM profiles WHERE uid=? AND active=1 ORDER BY assigned,pid LIMIT -1 OFFSET ?",
        (uid, slots),
    ).fetchall():
        suspend(c, uid, row[0])


def issue(c, uid, source, d, now, comment="", replace=False):
    ends = now + d["days"] * DAY if d["days"] else None
    old = license_info(c, uid, now)
    if old["status"] == "none":
        c.execute(
            """INSERT INTO licenses(uid,license_id,status,issued,activated,ends,slots,features,source,comment)
          VALUES(?,?,'active',?,?,?,?,?,?,?)""",
            (uid, ident(), now, now, ends, d["slots"], d["features"], source, comment),
        )
    elif replace:
        # An explicit administrator replacement is a new grant. Existing
        # device sessions cannot silently inherit the replacement terms.
        invalidate(c, uid)
        trim(c, uid, d["slots"])
        c.execute(
            """UPDATE licenses SET status='active',issued=?,activated=?,ends=?,slots=?,
          features=?,source=?,comment=?,rev=rev+1,generation=generation+1 WHERE uid=?""",
            (
                now,
                now,
                ends,
                d["slots"],
                d["features"],
                source,
                comment,
                uid,
            ),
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
            invalidate(c, uid)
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
    if key["badge"]:
        c.execute(
            "INSERT OR IGNORE INTO badges(uid,badge) VALUES(?,?)",
            (uid, key["badge"]),
        )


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
            replace=d.get("replace") is True,
        )
        marks = badge(d)
        if marks:
            c.execute(
                "INSERT OR IGNORE INTO badges(uid,badge) VALUES(?,?)",
                (uid, marks),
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
        invalidate(c, uid)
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


def lookup_user(c, d):
    """Resolve an administrative recipient by immutable uid first.

    `target` exists for the older Telegram/CLI proposals; the browser direct
    grant uses the immutable uid returned by search, never a mutable label.
    """
    if "uid" in d:
        uid = string(d, "uid", 64)
        require(re.fullmatch("[A-Za-z0-9_-]{1,64}", uid), 422, "user")
        user = one(c, "SELECT * FROM users WHERE uid=?", uid)
        require(user, 404, "user")
        return user
    target = string(d, "target", 64)
    user = one(
        c, "SELECT * FROM users WHERE username=? COLLATE NOCASE", target
    )
    if not user and re.fullmatch("[1-9][0-9]{8}", target):
        user = one(c, "SELECT * FROM users WHERE kkid=?", int(target))
    if not user and re.fullmatch("[a-f0-9]{32}", target):
        user = one(c, "SELECT * FROM users WHERE uid=?", target)
    require(user, 404, "user")
    return user


def overview(c, now):
    rows = c.execute(
        """SELECT uid,username,kkid,state,role,created FROM users
        WHERE state!='bootstrap' ORDER BY created DESC LIMIT 200"""
    ).fetchall()
    testers = []
    expiring = 0
    active_licenses = 0
    for row in rows:
        uid = row["uid"]
        lic = license_info(c, uid, now)
        marks = [
            x[0] for x in c.execute("SELECT badge FROM badges WHERE uid=?", (uid,))
        ]
        if lic["status"] == "none" and "Beta Tester" not in marks:
            continue
        used, total = one(
            c,
            """SELECT coalesce(sum(active),0),count(*)
            FROM profiles WHERE uid=?""",
            uid,
        )
        devices = one(
            c,
            """SELECT count(*) FROM devices d JOIN licenses l USING(uid)
            JOIN profiles p USING(uid,pid)
            WHERE d.uid=? AND d.expires>?
            AND (d.seen IS NOT NULL OR d.created>?)
            AND d.generation=l.generation AND d.profile_rev=p.rev""",
            uid,
            now,
            now - 600,
        )[0]
        last_seen = max(
            filter(
                None,
                (
                    one(
                        c,
                        "SELECT max(seen) FROM profiles WHERE uid=?",
                        uid,
                    )[0],
                    one(
                        c,
                        "SELECT max(seen) FROM devices WHERE uid=?",
                        uid,
                    )[0],
                ),
            ),
            default=None,
        )
        if lic["status"] == "active":
            active_licenses += 1
            if lic["ends"] is not None and lic["ends"] <= now + 7 * DAY:
                expiring += 1
        testers.append(
            dict(
                uid=uid,
                username=row["username"],
                kkid=row["kkid"],
                state=row["state"],
                role=row["role"],
                badges=marks,
                license=lic,
                used=used,
                profiles=total,
                devices=devices,
                last_seen=last_seen,
            )
        )
    return {
        "now": now,
        "counts": {
            "testers": len(testers),
            "active_licenses": active_licenses,
            "expiring_7d": expiring,
            "profiles": sum(x["used"] for x in testers),
            "devices": sum(x["devices"] for x in testers),
            "keys": one(c, "SELECT count(*) FROM license_keys")[0],
        },
        "testers": testers,
    }


def admin(c, actor, d, now):
    role = actor["role"]
    action = string(d, "action")
    require(
        action == "overview" and role in ("owner", "admin")
        or role == "owner"
        or one(c, "SELECT 1 FROM permissions WHERE role=? AND action=?", role, action),
        403,
        "permission",
    )
    if action == "search":
        target = string(d, "target", 64)
        users = []
        for row in c.execute(
            """SELECT uid,username,kkid,state,role FROM users
            WHERE instr(lower(username),lower(?))>0
            OR CAST(kkid AS TEXT)=? OR uid=? LIMIT 20""",
            (target, target, target),
        ):
            data = dict(row)
            uid = data.pop("uid")
            if role != "moderator":
                data.update(snapshot(c, uid, now))
                data["uid"] = uid
            users.append(data)
        return {"users": users}
    if action == "overview":
        return overview(c, now)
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
        accounts = {
            digest(x["uid"]): dict(uid=x["uid"], username=x["username"], kkid=x["kkid"])
            for x in c.execute("SELECT uid,username,kkid FROM users")
        }
        keys = []
        for row in c.execute(
            """SELECT id,mask,expires,revoked,uses,days,slots,features,comment,
            badge,batch FROM license_keys ORDER BY rowid DESC LIMIT 100"""
        ):
            details = [
                dict(x, account=accounts.get(x["subject"]))
                for x in c.execute(
                    "SELECT subject,at FROM activations WHERE id=?", (row["id"],)
                )
            ]
            data = dict(row, activated=len(details), history=details)
            data["status"] = (
                "revoked"
                if data["revoked"]
                else "expired"
                if data["expires"] <= now
                else "used"
                if data["activated"] >= data["uses"]
                else "partly_used"
                if data["activated"]
                else "unused"
            )
            keys.append(data)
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
        user = lookup_user(c, d)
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
        token = string(d, "token", 128)
        if op == "device/logout":
            # A lapse in entitlement must never prevent self-revocation.
            # Ignore all supplied account/profile/device IDs.
            c.execute("DELETE FROM devices WHERE digest=?", (digest(token),))
            return {}
        from .accounts import AVATARS, NATIVE_AVATARS

        row = device(c, token, now)
        uid = row["uid"]
        user = account(c, uid)
        lic = license_info(c, uid, now)
        # Revalidation runs periodically. Avoid materializing all sibling
        # profiles and sessions (including their private metadata).
        used = one(c, "SELECT count(*) FROM profiles WHERE uid=? AND active=1", uid)[0]
        profile = one(
            c, "SELECT name,roblox FROM profiles WHERE uid=? AND pid=?", uid, row["pid"]
        )
        avatar = AVATARS.get(user["avatar"])
        return dict(
            **{k: user[k] for k in ("username", "display", "kkid", "avatar", "state", "role")},
            license=lic,
            term="lifetime" if lic["ends"] is None else "timed",
            avatar_asset=NATIVE_AVATARS.get(user["avatar"]) if avatar else None,
            avatar_label=avatar[0] if avatar else None,
            badges=[x[0] for x in c.execute("SELECT badge FROM badges WHERE uid=?", (uid,))],
            used=used,
            free=max(0, lic["slots"] - used),
            profile=profile["name"],
            roblox=profile["roblox"],
            profile_id=row["pid"],
            device=row["name"],
            seen=now,
            expires=max(row["expires"], now + 30 * DAY),
        )
    user = account(c, uid)
    if op == "me":
        return snapshot(c, uid, now)
    if op == "admin":
        return admin(c, user, d, now)
    if op in ("profiles", "assign", "profiles/edit", "profiles/delete"):
        return profiles(c, uid, op, d, now)
    if op == "devices/edit":
        did = string(d, "did")
        require(one(c, "SELECT 1 FROM devices WHERE uid=? AND did=?", uid, did), 404, "device")
        group = logical_device(did)
        c.execute("UPDATE devices SET name=? WHERE uid=? AND (did=? OR (? AND substr(did,1,22)=?))",
                  (string(d, "name"), uid, did, group != did, group))
    elif op == "revoke":
        revoke(c, uid, string(d, "did"))
    elif op == "trial":
        claim(c, uid, now)
    elif op == "activate":
        activate(c, uid, d, now)
    else:
        require(False, 404, "route")
    return {}
