"""KK identities. No transport may supply a uid or an administrative role."""

import json
import re
import secrets
import sqlite3
import threading
from urllib.parse import urlsplit
from contextlib import closing
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pyotp
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError

from .protocol import Error, require
from .storage import digest


AVATARS = json.loads(Path(__file__).with_name("avatars.json").read_text())


# The native allowlist is a release artifact, never populated from a user field.
NATIVE_AVATARS = json.loads(Path(__file__).with_name("avatar_assets.json").read_text())


def migrate(db, *, w25_lab=False):
    """Default schema is 002–007. Only an explicit isolated W2.5 opt-in adds 008."""
    require(type(w25_lab) is bool, 503, "schema_mode")
    with db.tx() as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS schema_versions(v INTEGER PRIMARY KEY, checksum TEXT, applied INTEGER)"
        )
        seen = {v for (v,) in c.execute("SELECT v FROM schema_versions")}
        require(seen <= {2, 3, 4, 5, 6, 7, 8}, 503, "schema_unsupported")
        versions = (2, 3, 4, 5, 6, 7)
        if w25_lab or 8 in seen:
            # Existing extensions are checksum-verified even if currently disabled.
            versions += (8,)
        for v in versions:
            body = Path(__file__).with_name(f"{v:03}.sql").read_text(encoding="utf-8")
            checksum = digest(body.encode())
            row = c.execute(
                "SELECT checksum FROM schema_versions WHERE v=?", (v,)
            ).fetchone()
            if row:
                require(row[0] == checksum, 503, "schema_checksum")
                continue
            sql = ""
            for char in body:
                sql += char
                if char == ";" and sqlite3.complete_statement(sql):
                    c.execute(sql)
                    sql = ""
            require(not sql.strip(), 503, "migration")
            c.execute(
                "INSERT INTO schema_versions VALUES(?,?,?)", (v, checksum, db.now())
            )
        from .graph import install
        install(c)
        require(
            not c.execute("PRAGMA foreign_key_check").fetchone(), 503, "foreign_key"
        )


def secret():
    return secrets.token_urlsafe(32)


def hashed(value):
    return digest(value.encode())


def get(c, q, *args):
    return c.execute(q, args).fetchone()


def identity(c, kind, value):
    r = get(c, "SELECT uid FROM identities WHERE kind=? AND value=?", kind, value)
    return r and r[0]


def new_user(c, now, state):
    uid = secrets.token_hex(16)
    c.execute(
        "INSERT INTO users(uid,kkid,state,created) VALUES(?,?,?,?)",
        (uid, 100000000 + secrets.randbelow(900000000), state, now),
    )
    return uid


def session(c, browser, now):
    return get(
        c,
        "SELECT * FROM web_sessions WHERE token=? AND expires>? AND seen>?",
        browser,
        now,
        now - 43200,
    )


def issue(c, uid, browser, now, remember=False):
    key = secret()
    c.execute("DELETE FROM web_sessions WHERE token=?", (browser,))
    c.execute(
        "INSERT INTO web_sessions VALUES(?,?,?,?,?,?)",
        (
            secrets.token_hex(16),
            uid,
            hashed(key),
            now,
            now,
            now + (604800 if remember else 43200),
        ),
    )
    return {"_cookie": key}


def clean(c, now):
    c.execute("DELETE FROM web_sessions WHERE seen<=?", (now - 43200,))
    for table in ("challenges", "admin_requests", "web_sessions"):
        c.execute(f"DELETE FROM {table} WHERE expires<=?", (now,))
    c.execute("DELETE FROM processed_updates WHERE created<?", (now - 172800,))
    c.execute(
        "DELETE FROM users WHERE state='bootstrap' AND created<=?", (now - 86400,)
    )


def validate_public_origin(origin):
    try:
        url = urlsplit(origin)
        valid = (
            url.scheme == "https"
            and bool(url.hostname)
            and not url.username
            and not url.password
            and not url.path
            and not url.query
            and not url.fragment
            and origin == "https://" + url.netloc
            and url.netloc == url.netloc.lower()
            and re.fullmatch(r"[a-z0-9.-]+(?::[0-9]+)?", url.netloc)
            and (url.port is None or 0 < url.port <= 65535)
        )
    except (ValueError, TypeError, AttributeError):
        valid = False
    require(valid, 422, "invalid_public_origin")
    return origin


class Accounts:
    def __init__(self, db, mail, origin="https://kk.michaelswarm.site", mfa=None,
                 bot_username="KKarta_app"):
        self.db, self.mail, self.mfa = db, mail, mfa or {}
        self.origin = validate_public_origin(origin)
        require(re.fullmatch(r"[A-Za-z0-9_]{5,32}", bot_username), 422, "invalid_bot_username")
        self.bot_username = bot_username
        self.ph = PasswordHasher(
            time_cost=2, memory_cost=19456, parallelism=1, type=Type.ID
        )
        self.dummy = self.ph.hash(secret())
        self.slot = threading.BoundedSemaphore(1)

    def bootstrap_owner(self, uid):
        with self.db.tx() as c:
            if get(c, "SELECT 1 FROM initialization WHERE name='owner'"):
                return
            require(
                uid in self.mfa
                and c.execute(
                    "UPDATE users SET role='owner' WHERE uid=? AND state='active' AND role='user'",
                    (uid,),
                ).rowcount,
                403,
                "owner",
            )
            c.execute("INSERT INTO initialization VALUES('owner',?)", (self.db.now(),))
            c.execute("INSERT OR IGNORE INTO badges VALUES(?,'Founder')", (uid,))
            c.execute("DELETE FROM web_sessions WHERE uid=?", (uid,))

    def configure_owner(self, kkid, telegram, seed):
        """Operator-only bootstrap; both verified identities must match.
        Keep these settings on restarts to restore the owner's MFA mapping.
        """
        require(
            re.fullmatch(r"[1-9][0-9]{8}", kkid)
            and re.fullmatch(r"[1-9][0-9]{0,19}", telegram)
            and re.fullmatch(r"[A-Z2-7]{32}", seed),
            422, "invalid_owner_config",
        )
        with self.db.tx() as c:
            row = get(c, """SELECT u.uid,u.role FROM users u
                JOIN identities t ON t.uid=u.uid AND t.kind='telegram'
                JOIN identities e ON e.uid=u.uid AND e.kind='email'
                JOIN credentials p ON p.uid=u.uid
                WHERE u.kkid=? AND t.value=? AND u.state='active'""",
                int(kkid), telegram)
            require(row, 403, "owner_identity_mismatch")
            uid = row["uid"]
            initialized = get(c, "SELECT 1 FROM initialization WHERE name='owner'")
            if initialized:
                require(row["role"] == "owner", 403, "owner_already_initialized")
            else:
                require(row["role"] == "user", 403, "owner")
                c.execute("UPDATE users SET role='owner' WHERE uid=?", (uid,))
                c.execute("INSERT INTO initialization VALUES('owner',?)", (self.db.now(),))
                c.execute("INSERT OR IGNORE INTO badges VALUES(?,'Founder')", (uid,))
                c.execute("DELETE FROM web_sessions WHERE uid=?", (uid,))
                c.execute(
                    "INSERT INTO audit VALUES(?,?,?,?,?,?,?,?)",
                    (secrets.token_hex(16), uid, uid, "owner_bootstrap",
                     "operator_config", self.db.now(),
                     json.dumps({"role": "owner"}), hashed("owner_bootstrap:" + uid)),
                )
            require(uid not in self.mfa or secrets.compare_digest(self.mfa[uid], seed),
                    403, "owner_mfa_conflict")
        self.mfa[uid] = seed

    def passwords(self, browser, op, d):
        """Argon2 outside the write lock. Re-check the credential version at commit."""
        now = self.db.now()
        uid = old = new = None
        with closing(self.db.connect()) as c:
            if op == "login":
                name = d["login"].strip().lower()
                r = get(c, "SELECT uid FROM users WHERE username=?", name)
                uid = r[0] if r else identity(c, "email", name)
            else:
                s = session(c, browser, now)
                uid = s and s["uid"]
            r = get(c, "SELECT phc FROM credentials WHERE uid=?", uid)
            old = r and r[0]
        password = d["password"]
        require(type(password) == str and len(password) <= 128)
        with self.slot:
            if op not in ("register/finish", "recover/finish"):
                try:
                    self.ph.verify(old or self.dummy, password)
                except VerifyMismatchError:
                    raise Error(401, "invalid_credentials") from None
                require(old, 401, "invalid_credentials")
            if op in ("register/finish", "recover/finish", "password"):
                value = d["new_password"] if op == "password" else password
                require(
                    type(value) == str
                    and 8 <= len(value) <= 128
                    and len(set(value)) >= 6
                    and value.lower()
                    not in (
                        "123456789012345", "password123456789", "qwertyuiopasdfgh",
                        "12345678", "123456789", "1234567890", "password",
                        "password1", "password123", "qwerty123", "qwertyui",
                        "qwertyuiop", "abc12345", "iloveyou", "1q2w3e4r",
                    ),
                    422,
                    "weak_password",
                )
                new = self.ph.hash(value)
        return uid, old, new

    def request(self, cookie, op, d):
        if op == "pair" and d.get("mode") == "device_login":
            # An explicit device grant, never a browser session. A Roblox identity
            # hint may select the matching active profile or create/bind one within
            # the license limit; older clients without the hint keep the old
            # single-active-profile rule.
            from .rights import native_profile, pairing, string
            require(d.get("approve") is True)
            uid, version, _ = self.passwords(None, "login", d)
            with self.db.tx() as c:
                now = self.db.now()
                require(get(c, "SELECT 1 FROM credentials JOIN users USING(uid) WHERE uid=? AND phc=? AND state='active'",
                            uid, version), 401, "invalid_credentials")
                native = "roblox" in d
                pair_request = {"name": string(d, "name", 48, "Karta native")}
                if native:
                    # Validate through the same pair path as browser pairing.
                    pair_request.update(
                        roblox=d.get("roblox"),
                        username=d.get("username"),
                        kind=d.get("kind"),
                    )
                    if "display" in d:
                        pair_request["display"] = d.get("display")
                pair = pairing(c, None, "pair", pair_request, now)
                if native:
                    hint = dict(
                        roblox=string(d, "roblox", 20),
                        username=string(d, "username", 20),
                        kind=string(d, "kind", 12),
                        display=string(d, "display", 48, string(d, "username", 20)),
                    )
                    target = native_profile(c, uid, hint)
                    decision = {
                        "user_code": pair["user_code"],
                        "approve": True,
                        "target": target["name"],
                    }
                    if "pid" in target:
                        decision["pid"] = target["pid"]
                        if target.get("bind"):
                            decision["bind"] = target["pid"]
                    else:
                        decision["new_profile"] = target["name"]
                        decision["roblox"] = hint["roblox"]
                else:
                    profiles = c.execute(
                        "SELECT pid FROM profiles WHERE uid=? AND active=1 LIMIT 2",
                        (uid,),
                    ).fetchall()
                    require(len(profiles) == 1, 409, "select_profile")
                    decision = {
                        "user_code": pair["user_code"],
                        "approve": True,
                        "pid": profiles[0][0],
                    }
                pairing(c, uid, "pair/decision", decision, now)
                return pairing(c, None, "pair/poll", {"device_code": pair["device_code"]}, now)
        browser = hashed(cookie)
        proof = None
        if op in (
            "login",
            "password",
            "register/finish",
            "recover/finish",
            "telegram/link/start",
            "telegram/unlink",
            "email/start",
            "logout-all",
            "deletion",
            "admin",
            "pilot/import",
            "w2/export",
            "w2/erase",
        ):
            proof = self.passwords(browser, op, d)
        elif op == "pair/decision" and "pair_ticket" not in d:
            proof = self.passwords(browser, op, d)
        with self.db.tx() as c:
            now = self.db.now()
            clean(c, now)
            s = session(c, browser, now)
            uid = s and s["uid"]
            if proof and proof[1]:
                r = get(c, "SELECT phc FROM credentials WHERE uid=?", proof[0])
                require(
                    r and r[0] == proof[1] and (op == "login" or uid == proof[0]),
                    401,
                    "unauthorized",
                )
            if op == "login":
                uid = proof[0]
                require(
                    get(c, "SELECT 1 FROM users WHERE uid=? AND state='active'", uid),
                    403,
                    "blocked",
                )
                result = issue(c, uid, browser, now, d.get("remember") is True)
                # Reuse this password check only for the chosen pending device.
                # This never approves a device or replaces an explicit decision.
                if "user_code" in d:
                    from .rights import pairing_code

                    code = pairing_code(d)
                    if get(
                        c,
                        "SELECT 1 FROM pairs WHERE code=? AND uid IS NULL AND expires>?",
                        code,
                        now,
                    ):
                        ticket = secret()
                        c.execute(
                            "INSERT INTO challenges(id,purpose,secret,uid,browser,code,expires) VALUES(?,?,?,?,?,?,?)",
                            (
                                secret(),
                                "pair",
                                hashed(ticket),
                                uid,
                                hashed(result["_cookie"]),
                                code,
                                now + 300,
                            ),
                        )
                        result["pair_ticket"] = ticket
                return result
            if s:
                require(
                    get(c, "SELECT 1 FROM users WHERE uid=? AND state!='blocked'", uid),
                    403,
                    "blocked",
                )
                c.execute("UPDATE web_sessions SET seen=? WHERE sid=?", (now, s["sid"]))
            if op in (
                "register/start",
                "recover/start",
                "register/finish",
                "recover/finish",
            ):
                return self.email(c, uid, browser, op, d, now, proof)
            if op in (
                "telegram/login/start",
                "telegram/login/finish",
                "telegram/link/start",
                "telegram/link/finish",
            ):
                return self.telegram(c, uid, browser, op, d, now)
            if op in ("pair", "pair/poll", "device", "device/logout"):
                from .rights import dispatch

                return dispatch(c, None, op, d, now)
            require(uid, 401, "unauthorized")
            if op == "pair/decision" and "pair_ticket" in d:
                from .rights import pairing_code

                require(
                    c.execute(
                        "DELETE FROM challenges WHERE purpose='pair' AND secret=? AND uid=? AND browser=? AND code=? AND expires>?",
                        (hashed(d["pair_ticket"]), uid, browser, pairing_code(d), now),
                    ).rowcount
                    == 1,
                    403,
                    "confirm_password",
                )
            result = self.member(c, uid, op, d, now, s, proof)
            # A CSRF-protected browser session may confirm its own pending
            # request. Inspection alone never authorizes a device.
            if op == "pair/inspect" and d.get("continue_session") is True:
                from .rights import pairing_code

                ticket = secret()
                c.execute(
                    "INSERT INTO challenges(id,purpose,secret,uid,browser,code,expires) VALUES(?,?,?,?,?,?,?)",
                    (secret(), "pair", hashed(ticket), uid, browser, pairing_code(d),
                     min(now + 300, result["expires"])),
                )
                result["pair_ticket"] = ticket
            return result

    def email(self, c, uid, browser, op, d, now, proof):
        purpose, stage = op.split("/")
        if stage == "start":
            email = d["email"].strip().lower()
            require(
                len(email) <= 254
                and re.fullmatch(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,63}", email),
                422,
                "email",
            )
            name = None
            owner = identity(c, "email", email)
            if purpose == "register":
                require(
                    not uid
                    or get(
                        c, "SELECT 1 FROM users WHERE uid=? AND state='bootstrap'", uid
                    ),
                    409,
                    "already_registered",
                )
                name = d["username"].strip()
                require(
                    d.get("consent") is True
                    and re.fullmatch("[a-zA-Z0-9_]{3,30}", name),
                    422,
                    "username",
                )
                require(
                    not get(c, "SELECT 1 FROM users WHERE username=?", name),
                    409,
                    "username_taken",
                )
                if owner:
                    self.mail(email, self.origin + "/login")
                    return {}
            else:
                if not owner:
                    return {}
                uid = owner
            token = secret()
            c.execute(
                "DELETE FROM challenges WHERE address=? AND purpose=?", (email, purpose)
            )
            c.execute(
                "INSERT INTO challenges(id,purpose,secret,uid,browser,address,username,expires) VALUES(?,?,?,?,?,?,?,?)",
                (
                    secret(),
                    purpose,
                    hashed(token),
                    uid,
                    browser if purpose == "register" and uid else None,
                    email,
                    name,
                    now + 900,
                ),
            )
            self.mail(
                email,
                self.origin
                + ("/verify#" if purpose == "register" else "/recover#")
                + token,
            )
            return {}
        r = get(
            c,
            "SELECT * FROM challenges WHERE secret=? AND purpose=? AND expires>?",
            hashed(d["token"]),
            purpose,
            now,
        )
        require(r, 400, "expired")
        owner = r["uid"]
        if purpose == "register":
            require(
                (not owner and not uid)
                or (owner and uid == owner and browser == r["browser"]),
                403,
                "original_browser",
            )
            avatar = d.get("avatar")
            require(isinstance(avatar, str) and avatar in AVATARS, 422, "avatar")
            owner = owner or new_user(c, now, "bootstrap")
            require(
                c.execute(
                    "UPDATE users SET username=?,display=?,avatar=?,state='active' WHERE uid=? AND state='bootstrap'",
                    (r["username"], r["username"], avatar, owner),
                ).rowcount,
                409,
                "conflict",
            )
            c.execute(
                "INSERT INTO identities VALUES(?,'email',?,?)",
                (owner, r["address"], now),
            )
            c.execute("INSERT INTO credentials VALUES(?,?)", (owner, proof[2]))
            c.execute("DELETE FROM challenges WHERE id=? OR uid=?", (r["id"], owner))
            return issue(c, owner, browser, now)
        require(owner == identity(c, "email", r["address"]), 403, "denied")
        self.reset(c, owner, True)
        c.execute("UPDATE credentials SET phc=? WHERE uid=?", (proof[2], owner))
        return {"_cookie": secret()}

    def telegram(self, c, uid, browser, op, d, now):
        _, kind, stage = op.split("/")
        if kind == "link":
            require(
                uid
                and get(c, "SELECT 1 FROM users WHERE uid=? AND state='active'", uid),
                401,
                "unauthorized",
            )
        if stage == "start":
            rid = secrets.token_urlsafe(16)
            code = f"{secrets.randbelow(1000000):06}"
            key = secret()
            c.execute(
                "INSERT INTO challenges(id,purpose,secret,uid,browser,code,expires) VALUES(?,?,?,?,?,?,?)",
                (rid, kind, hashed(key), uid, browser, code, now + 300),
            )
            return dict(
                url="https://t.me/" + self.bot_username + "?start=" + rid, code=code, secret=key
            )
        r = get(
            c,
            "SELECT * FROM challenges WHERE secret=? AND browser=? AND purpose=? AND expires>?",
            hashed(d["secret"]),
            browser,
            kind,
            now,
        )
        require(r, 400, "expired")
        tg = r["telegram"]
        if not tg:
            return {"pending": True}
        if d.get("confirm") is not True:
            return {"telegram": tg}
        require(r["uid"] == uid or kind == "login", 403, "denied")
        if kind == "link":
            c.execute("INSERT INTO identities VALUES(?,'telegram',?,?)", (uid, tg, now))
        else:
            uid = identity(c, "telegram", tg)
            require(
                uid
                and uid == r["uid"]
                and get(c, "SELECT 1 FROM users WHERE uid=? AND state!='blocked'", uid),
                403,
                "denied",
            )
        c.execute("DELETE FROM challenges WHERE id=?", (r["id"],))
        return issue(c, uid, browser, now)

    def bot(self, tg, op, d):
        require(tg.isdigit() and int(tg) > 0)
        with self.db.tx() as c:
            now = self.db.now()
            clean(c, now)
            update = d.pop("_update_id", None)
            if update is not None:
                require(
                    c.execute(
                        "INSERT OR IGNORE INTO processed_updates VALUES(?,?)",
                        (update, now),
                    ).rowcount,
                    409,
                    "duplicate",
                )
            uid = identity(c, "telegram", tg)
            if op == "create":
                require(d.get("consent") is True)
                if not uid:
                    uid = new_user(c, now, "bootstrap")
                    c.execute(
                        "INSERT INTO identities VALUES(?,'telegram',?,?)",
                        (uid, tg, now),
                    )
                op = "me"
            if op in ("inspect", "confirm"):
                r = get(
                    c,
                    "SELECT * FROM challenges WHERE id=? AND purpose IN ('login','link') AND telegram IS NULL AND expires>?",
                    d["request_id"],
                    now,
                )
                require(r, 400, "expired")
                require(bool(uid) == (r["purpose"] == "login"), 409, "identity")
                if op == "confirm":
                    require(d["code"] == r["code"], 403, "code")
                    c.execute(
                        "UPDATE challenges SET telegram=?,uid=? WHERE id=?",
                        (tg, uid or r["uid"], r["id"]),
                    )
                return dict(code=r["code"], purpose=r["purpose"])
            require(uid, 401, "unauthorized")
            if op == "cancel":
                require(
                    c.execute(
                        "DELETE FROM users WHERE uid=? AND state='bootstrap'", (uid,)
                    ).rowcount,
                    403,
                    "denied",
                )
                return {}
            require(
                op
                in (
                    "me",
                    "admin",
                    "language",
                    "trial",
                    "revoke",
                    "stats",
                    "stats/configure",
                    "profiles",
                    "assign",
                ),
                403,
                "denied",
            )
            return self.member(c, uid, op, d, now, None, None)

    def reset(self, c, uid, unlink=False):
        from . import account_stats, rights

        if unlink:
            account_stats.unlink(c, uid)
            c.execute("DELETE FROM identities WHERE uid=? AND kind='telegram'", (uid,))
        rights.revoke_all(c, uid)
        for table in ("web_sessions", "challenges", "admin_requests"):
            c.execute(f"DELETE FROM {table} WHERE uid=?", (uid,))

    def member(self, c, uid, op, d, now, s, proof):
        from . import account_stats, rights

        u = dict(get(c, "SELECT * FROM users WHERE uid=?", uid))
        require(u["state"] != "blocked", 403, "blocked")
        if op.startswith("w2/"):
            from . import telemetry

            action = op[3:]
            require(telemetry.enabled() and action in telemetry.WEB and s, 404, "private")
            if action in ("erase", "export"):
                require(proof and proof[0] == uid and proof[1], 401, "unauthorized")
            result = telemetry.owner(c, uid, action, d, now)
            index = getattr(self.db, "w26_receipts", None)
            if index is not None and action in ("consent","erase"):
                index.forget(d["pid"])   # Conservative even if a later commit fails.
            return result
        if op == "logout":
            c.execute("DELETE FROM web_sessions WHERE sid=?", (s["sid"],))
            return {"_cookie": secret()}
        if op == "me":
            del u["uid"]
            from .telemetry import permitted, pilot
            if s and permitted(c, uid):
                u["telemetry_lab"] = True
            prefs = get(c, "SELECT skin,theme,numbers,motion,hives,statistics,collections FROM appearance WHERE uid=?", uid)
            u["appearance"] = dict(prefs) if prefs else None
            u.update(email=None, telegram=None, sessions=[])
            u.update(
                dict(c.execute("SELECT kind,value FROM identities WHERE uid=?", (uid,)))
            )
            if s:
                u["sessions"] = [
                    dict(r, current=r["sid"] == s["sid"])
                    for r in c.execute(
                        "SELECT sid,created,seen FROM web_sessions WHERE uid=? AND seen>? ORDER BY seen DESC",
                        (uid, now - 43200),
                    )
                ]
            if u["state"] == "active":
                u.update(rights.dispatch(c, uid, op, {}, now))
                if pilot() and u.get("telemetry_lab"):
                    u["pilot_profiles"] = [p["pid"] for p in u["profiles"]
                                           if p["active"] and permitted(c,uid,p["pid"])]
            return u
        require(u["state"] == "active", 403, "verify_email")
        if op == "profile/card":
            from .visibility import member_card

            return member_card(c, d.get("kkid"))
        if op == "email/start":
            address = d["email"].strip().lower()
            require(len(address) <= 254 and re.fullmatch(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,63}", address), 422, "email")
            c.execute("DELETE FROM challenges WHERE uid=? AND purpose='change'", (uid,))
            if not identity(c, "email", address):
                token = secret()
                c.execute(
                    "INSERT INTO challenges(id,purpose,secret,uid,browser,address,expires) VALUES(?,'change',?,?,?,?,?)",
                    (secret(), hashed(token), uid, s["sid"], address, now + 900),
                )
                self.mail(address, self.origin + "/security#" + token)
            return {}
        if op == "email/finish":
            r = get(c, "SELECT address FROM challenges WHERE purpose='change' AND uid=? AND browser=? AND secret=? AND expires>?",
                    uid, s["sid"], hashed(d["token"]), now)
            require(r, 400, "expired")
            require(c.execute("UPDATE identities SET value=?,verified=? WHERE uid=? AND kind='email'",
                              (r["address"], now, uid)).rowcount == 1, 409, "conflict")
            self.reset(c, uid)
            return {"_cookie": secret()}
        if op == "sessions/revoke":
            require(
                c.execute(
                    "DELETE FROM web_sessions WHERE sid=? AND uid=?", (d["sid"], uid)
                ).rowcount,
                404,
                "missing",
            )
            return {}
        if op in ("password", "logout-all", "deletion", "telegram/unlink"):
            self.reset(c, uid, op == "telegram/unlink")
            if op == "password":
                c.execute("UPDATE credentials SET phc=? WHERE uid=?", (proof[2], uid))
            if op == "deletion":
                require(d.get("confirm") is True and u["role"] == "user", 403, "denied")
                account_stats.erase(c, uid)
                c.execute("DELETE FROM users WHERE uid=?", (uid,))
            return {"_cookie": secret()}
        if op in ("settings", "language"):
            require(d["lang"] in ("ru", "en"))
            if op == "language":
                c.execute("UPDATE users SET lang=? WHERE uid=?", (d["lang"], uid))
                return {}
            try:
                ZoneInfo(d["tz"])
            except (ZoneInfoNotFoundError, ValueError):
                raise Error(422, "timezone") from None
            require(
                all(
                    type(d.get(k, "")) == str and len(d.get(k, "")) <= n
                    for k, n in (
                        ("display", 48),
                        ("bio", 300),
                        ("avatar", 64),
                        ("tz", 64),
                    )
                )
            )
            avatar = d.get("avatar", "")
            require(not avatar or avatar in AVATARS, 422, "avatar")
            if "appearance" in d:
                a = d["appearance"]
                flags = ("motion", "hives", "statistics", "collections")
                require(type(a) is dict and a["skin"] in ("Graphite", "Soft Glass", "Native")
                        and a["theme"] in ("light", "dark", "system")
                        and a["numbers"] in ("auto", "ru-RU", "en-US")
                        and all(type(a[k]) is bool for k in flags))
                c.execute("INSERT OR REPLACE INTO appearance VALUES(?,?,?,?,?,?,?,?)",
                          (uid, a["skin"], a["theme"], a["numbers"], *(a[k] for k in flags)))
            c.execute(
                "UPDATE users SET display=?,avatar=?,lang=?,tz=?,bio=?,public=? WHERE uid=?",
                (
                    d["display"].strip() or u["username"],
                    d.get("avatar", ""),
                    d["lang"],
                    d["tz"],
                    d.get("bio", ""),
                    d.get("public") is True,
                    uid,
                ),
            )
            return {}
        if op == "stats":
            return account_stats.snapshot(c, uid, d["pid"], now)
        if op == "stats/configure":
            return (
                account_stats.configure(
                    c,
                    uid,
                    d["pid"],
                    now,
                    d["upload"],
                    d["auto"],
                    **{
                        k: d[k]
                        for k in ("rev", "alerts", "quiet", "visible", "lang", "tz")
                        if k in d
                    },
                )
                or {}
            )
        if op == "pilot/import":
            require(u["role"] == "owner" and d.get("confirm") is True, 403, "denied")
            self.factor(c, uid, d, now)
            account_stats.import_pilot(c, uid, d["pid"], now, d["source_pid"])
            c.execute(
                "INSERT INTO audit VALUES(?,?,?,?,?,?,?,?)",
                (
                    secrets.token_hex(16),
                    uid,
                    uid,
                    "pilot_import",
                    "migration",
                    now,
                    json.dumps({"profile": d["pid"]}),
                    hashed(d["source_pid"]),
                ),
            )
            return {}
        if op in ("admin", "admin/preview"):
            require(u["role"] != "user", 403, "denied")
            if not s:
                rid = secret()
                command = {
                    k: v
                    for k, v in d.items()
                    if k not in ("password", "otp", "id_from_bot")
                }
                c.execute(
                    "INSERT INTO admin_requests VALUES(?,?,?,?)",
                    (rid, uid, json.dumps(command), now + 300),
                )
                return {"url": self.origin + "/admin#" + rid}
            if op == "admin/preview" or "id_from_bot" in d:
                rid = d["id"] if op == "admin/preview" else d["id_from_bot"]
                r = get(
                    c,
                    "SELECT command FROM admin_requests WHERE id=? AND uid=? AND expires>?",
                    rid,
                    uid,
                    now,
                )
                require(r, 404, "expired")
                command = json.loads(r[0])
                if op == "admin/preview":
                    return {"command": command}
                c.execute("DELETE FROM admin_requests WHERE id=?", (rid,))
            else:
                command = {k: v for k, v in d.items() if k not in ("password", "otp")}
            require(d.get("confirm") is True, 403, "confirm")
            self.factor(c, uid, d, now)
            command["confirm"] = True
            result = rights.dispatch(c, uid, "admin", command, now)
            if command["action"] == "health":
                result["mail"] = type(self.mail).__name__
                result["mail_failures"] = getattr(self.mail, "failed", 0)
                result["telegram_links"] = get(
                    c, "SELECT count(*) FROM identities WHERE kind='telegram'"
                )[0]
                result["active_devices"] = get(
                    c,
                    """SELECT count(*) FROM devices d JOIN licenses l USING(uid)
                    JOIN profiles p USING(uid,pid)
                    WHERE d.expires>? AND d.generation=l.generation
                    AND d.profile_rev=p.rev""",
                    now,
                )[0]
            return result
        require(
            op
            in (
                "profiles",
                "profiles/edit",
                "profiles/delete",
                "assign",
                "revoke",
                "activate",
                "trial",
                "devices/edit",
                "pair/inspect",
                "pair/decision",
            ),
            404,
            "missing",
        )
        return rights.dispatch(c, uid, op, d, now)

    def factor(self, c, uid, d, now):
        seed = self.mfa.get(uid)
        require(
            seed
            and type(d.get("otp")) == str
            and pyotp.TOTP(seed).verify(d["otp"], for_time=now),
            403,
            "mfa",
        )
        step = now // 30
        require(
            c.execute(
                "INSERT INTO mfa_used VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET step=excluded.step WHERE step<excluded.step",
                (uid, step),
            ).rowcount,
            403,
            "otp_used",
        )
