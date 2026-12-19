import tempfile
import unittest
from contextlib import closing
from pathlib import Path
import pyotp
from aiohttp.test_utils import TestClient, TestServer
from kk.account_stats import AccountStats
from kk.accounts import Accounts, secret
from kk.api import application
from kk.cabinet import MemoryMail, install, COOKIE
from kk.pipeline import Local
from kk.protocol import Error


class Core(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now = 1800000000
        self.db = AccountStats(Path(tmp.name) / "test", clock=lambda: self.now)
        self.mail = MemoryMail()
        self.a = Accounts(self.db, self.mail)
        self.cookie = secret()
        self.pw = secret()

    def call(self, op, **d):
        r = self.a.request(self.cookie, op, d)
        self.cookie = r.pop("_cookie", self.cookie)
        return r

    def register(self):
        self.call(
            "register/start", username="KonturnayaKarta", email="Test@example.org", consent=True
        )
        token = self.mail.messages[-1][1].split("#")[1]
        for invalid in ({}, {"avatar": "unknown"}):
            with self.assertRaises(Error) as error:
                self.call("register/finish", token=token, password=self.pw, **invalid)
            self.assertEqual(error.exception.reason, "avatar")
        self.call("register/finish", avatar="bee3d:Baby Bee", token=token, password=self.pw)
        self.assertEqual(self.call("me")["avatar"], "bee3d:Baby Bee")
        with self.assertRaises(Error):
            self.call("register/finish", avatar="bee3d:Baby Bee", token=token, password=self.pw)
        return self.call("me")

    def tg(self, kind):
        r = self.call("telegram/" + kind + "/start", password=self.pw)
        op = "telegram/" + kind + "/finish"
        self.assertTrue(self.call(op, secret=r["secret"])["pending"])
        self.a.bot(
            "77", "confirm", dict(request_id=r["url"].split("=")[1], code=r["code"])
        )
        with self.assertRaises(Error):
            self.a.request(secret(), op, dict(secret=r["secret"], confirm=True))
        self.call(op, secret=r["secret"], confirm=True)

    def test_email_change_bound_to_session_and_revokes(self):
        self.register()
        original = self.cookie
        self.call("email/start", email="new@example.org", password=self.pw)
        token = self.mail.messages[-1][1].split("#")[1]
        other = self.a.request(secret(), "login", {"login":"Test@example.org","password":self.pw})["_cookie"]
        with self.assertRaises(Error):
            self.a.request(other, "email/finish", {"token":token})
        self.call("email/finish", token=token)
        for cookie in (original, other):
            with self.assertRaises(Error):
                self.a.request(cookie, "me", {})
        self.call("login", login="new@example.org", password=self.pw)
        self.assertEqual(self.call("me")["email"], "new@example.org")
        with self.assertRaises(Error):
            self.call("email/finish", token=token)

    def test_w1_settings_and_legacy_update(self):
        self.register()
        a = dict(theme="system", skin="Native", numbers="auto", motion=False,
                 hives=True, statistics=False, collections=False)
        data = dict(display="Test", lang="en", tz="UTC", avatar="bee3d:Baby Bee")
        self.call("settings", appearance=a, **data)
        self.call("settings", **data)
        self.assertEqual(self.call("me")["appearance"], a)
        for change in (dict(avatar="https://invalid.example"),dict(appearance=dict(a,motion="false"))):
            with self.assertRaises(Error):
                self.call("settings", **(data | change))
        self.assertFalse(self.call("me")["public"])
        self.assertEqual(self.call("me")["avatar"], data["avatar"])

    def test_card_projection_and_immediate_withdrawal(self):
        target = str(self.register()["kkid"])
        owner = self.cookie
        self.cookie = secret()
        self.call("register/start", username="Observer", email="observer@example.org", consent=True)
        self.call("register/finish", avatar="bee3d:Baby Bee", token=self.mail.messages[-1][1].split("#")[1], password=self.pw)
        with self.assertRaises(Error):
            self.call("profile/card", kkid=target)
        a = dict(theme="light", skin="Native", numbers="auto", motion=False,
                 hives=False, statistics=False, collections=False)
        settings = dict(display="Test", lang="ru", tz="UTC", appearance=a, public=True)
        self.a.request(owner, "settings", settings)
        view = self.call("profile/card", kkid=target)
        self.assertEqual(set(view), {"profile"})
        self.assertEqual(set(view["profile"]), {"display","username","avatar","bio","badges"})
        settings["public"] = False
        a["statistics"] = True
        self.a.request(owner, "settings", settings)
        self.assertEqual(self.call("profile/card", kkid=target), {"statistics":{"reports":0}})
        a["statistics"] = False
        self.a.request(owner, "settings", settings)
        with self.assertRaises(Error):
            self.call("profile/card", kkid=target)
        with self.assertRaises(Error):
            self.call("admin", action="overview", password=self.pw)

    def test_password_minimum_eight(self):
        self.call("register/start", username="KonturnayaKarta", email="test@example.org", consent=True)
        token = self.mail.messages[-1][1].split("#")[1]
        for password in ("Ab3!xyz", "12345678", "password", "qwerty123"):
            with self.assertRaises(Error) as err:
                self.call("register/finish", avatar="bee3d:Baby Bee", token=token, password=password)
            self.assertEqual(err.exception.reason, "weak_password")
        self.call("register/finish", avatar="bee3d:Baby Bee", token=token, password="Ab3!xyZ9")
        self.call("logout")
        self.call("login", login="konturnayakarta", password="Ab3!xyZ9")
        with self.assertRaises(Error):
            self.call("password", password="Ab3!xyZ9", new_password="Ab3!xyz")
        self.call("password", password="Ab3!xyZ9", new_password="N7!sD2qX")
        self.call("login", login="konturnayakarta", password="N7!sD2qX")
        self.call("recover/start", email="test@example.org")
        token = self.mail.messages[-1][1].split("#")[1]
        with self.assertRaises(Error):
            self.call("recover/finish", token=token, password="Ab3!xyz")
        self.call("recover/finish", token=token, password="Q9!mK4rV")
        self.call("login", login="konturnayakarta", password="Q9!mK4rV")

    def test_auto_edge_secret(self):
        from kk.edge_secret import resolve_edge, secret_path

        path = self.db.path.with_name("auto.sqlite")
        env = {"KK_AUTO_EDGE": "1"}
        key = resolve_edge(env, path, create=True)
        self.assertRegex(key, r"^[A-Za-z0-9_-]{43}$")
        self.assertEqual(secret_path(path).stat().st_mode & 0o777, 0o600)
        path.touch()
        self.assertEqual(resolve_edge(env, path, create=True), key)
        self.assertEqual(resolve_edge(dict(env, KK_EDGE_SECRET=key), path), key)
        with self.assertRaises(Error):
            resolve_edge(dict(env, KK_EDGE_SECRET="x" * 43), path)
        secret_path(path).unlink()
        with self.assertRaises(Error):
            resolve_edge(env, path, create=True)
        self.assertEqual(resolve_edge({"KK_EDGE_SECRET": key}, path), key)

    def test_deployment_preflight(self):
        from kk.__main__ import account_runtime, guard_legacy_database
        import sqlite3

        self.assertEqual(account_runtime({}, "local"),
                         ("https://kk.michaelswarm.site", None, False))
        base = {"KK_PUBLIC_ORIGIN": "https://kk-stage.example.org",
                "KK_EDGE_SECRET": "x" * 43}
        with self.assertRaises(Error):
            account_runtime(base, "telegram")
        smtp = dict(base, KK_SMTP_HOST="smtp.example.org",
                    KK_SMTP_FROM="KARTA <test@example.org>",
                    KK_SMTP_USER="test", KK_SMTP_PASSWORD="test-only")
        self.assertEqual(account_runtime(smtp, "telegram"),
                         (base["KK_PUBLIC_ORIGIN"], base["KK_EDGE_SECRET"], True))
        for bad in (dict(smtp, KK_PUBLIC_ORIGIN="http://example.org"),
                    dict(smtp, KK_EDGE_SECRET="short"),
                    dict(smtp, KK_SMTP_PASSWORD="")):
            with self.assertRaises(Error):
                account_runtime(bad, "telegram")

        path = self.db.path.with_name("legacy.sqlite")
        guard_legacy_database(path, {})
        self.assertFalse(path.exists())
        with closing(sqlite3.connect(path)) as c:
            c.execute("CREATE TABLE pilot(binding TEXT)")
            c.execute("INSERT INTO pilot VALUES('old-binding')")
            c.commit()
        with self.assertRaises(Error):
            guard_legacy_database(path, {})
        guard_legacy_database(path, {"KK_ALLOW_PILOT_MIGRATION": "1"})
        with closing(sqlite3.connect(path)) as c:
            self.assertEqual(c.execute("SELECT binding FROM pilot").fetchone()[0],
                             "old-binding")
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='schema_versions'").fetchone())
        guard_legacy_database(self.db.path, {})

    def test_staging_identity(self):
        from kk.accounts import validate_public_origin

        a = Accounts(self.db, self.mail, origin="https://kk-stage.example.org",
                     bot_username="KKarta_stage_bot")
        r = a.request(self.cookie, "telegram/login/start", {})
        self.assertTrue(r["url"].startswith("https://t.me/KKarta_stage_bot?start="))
        self.assertEqual(a.origin, "https://kk-stage.example.org")
        for value in ("http://example.org", "https://example.org/", "https://user@example.org",
                      "https://example.org?x=1", "https://example.org#fragment", ""):
            with self.assertRaises(Error):
                validate_public_origin(value)

    def test_bootstrap(self):
        original = self.a.bot("77", "create", dict(consent=True))
        self.tg("login")
        user = self.register()
        self.assertEqual(original["kkid"], user["kkid"])
        self.assertEqual(user["email"], "test@example.org")
        self.assertEqual(user["telegram"], "77")
        self.call("telegram/unlink", password=self.pw)
        with self.assertRaises(Error):
            self.a.bot("77", "me", {})

    def test_recovery(self):
        u = self.register()
        self.tg("link")
        old = self.cookie
        self.call("logout")
        self.tg("login")
        self.assertEqual(u["kkid"], self.call("me")["kkid"])
        self.call("recover/start", email=u["email"])
        token = self.mail.messages[-1][1].split("#")[1]
        new = secret()
        self.call("recover/finish", token=token, password=new)
        with self.assertRaises(Error):
            self.call("recover/finish", token=token, password=new)
        with self.assertRaises(Error):
            self.a.request(old, "me", {})
        with self.assertRaises(Error):
            self.call("login", login="konturnayakarta", password=self.pw)
        self.call("login", login=u["email"], password=new)
        self.assertIsNone(self.call("me")["telegram"])
        self.call("deletion", confirm=True, password=new)
        with self.assertRaises(Error):
            self.call("me")

    def test_sessions(self):
        self.register()
        first = self.cookie
        self.cookie = secret()
        self.call("login", login="konturnayakarta", password=self.pw)
        sid = next(x["sid"] for x in self.call("me")["sessions"] if not x["current"])
        self.call("sessions/revoke", sid=sid)
        with self.assertRaises(Error):
            self.a.request(first, "me", {})
        self.call("password", password=self.pw, new_password=secret())
        with self.assertRaises(Error):
            self.call("me")

    def test_owner_identity_bootstrap(self):
        u = self.register()
        seed = pyotp.random_base32()
        kkid = str(u["kkid"])
        with self.assertRaises(Error):
            self.a.configure_owner(kkid, "77", seed)
        self.tg("link")
        with self.assertRaises(Error):
            self.a.configure_owner(kkid, "78", seed)
        with self.assertRaises(Error):
            self.a.configure_owner(kkid, "77", "bad")
        self.assertEqual(self.call("me")["role"], "user")
        self.a.configure_owner(kkid, "77", seed)
        with self.assertRaises(Error):
            self.call("me")
        self.call("login", login="konturnayakarta", password=self.pw)
        me = self.call("me")
        self.assertEqual(me["role"], "owner")
        self.assertIn("Founder", me["badges"])
        # A fresh process restores MFA from operator configuration.
        self.a = Accounts(self.db, self.mail)
        self.a.configure_owner(kkid, "77", seed)
        with self.assertRaises(Error):
            self.a.configure_owner(kkid, "78", seed)
        self.assertEqual(self.call("me")["role"], "owner")
        self.assertEqual(self.call("admin", action="health", confirm=True,
            password=self.pw, otp=pyotp.TOTP(seed).at(self.now))["accounts"], 1)

    def test_mfa(self):
        self.register()
        self.tg("link")
        with self.db.tx() as c:
            uid = c.execute("SELECT uid FROM users").fetchone()[0]
        self.a.mfa[uid] = pyotp.random_base32()
        self.a.bootstrap_owner(uid)
        self.call("login", login="konturnayakarta", password=self.pw)
        rid = self.a.bot(
            "77", "admin", dict(action="health", password="must-not-persist")
        )["url"].split("#")[1]
        with self.db.tx() as c:
            stored = c.execute(
                "SELECT command FROM admin_requests WHERE id=?", (rid,)
            ).fetchone()[0]
        self.assertNotIn("must-not-persist", stored)
        self.assertEqual(
            self.call("admin/preview", id=rid)["command"]["action"], "health"
        )
        with self.assertRaises(Error):
            self.call("admin", password=self.pw, confirm=True, id_from_bot=rid)
        otp = pyotp.TOTP(self.a.mfa[uid]).at(self.now)
        self.assertEqual(
            self.call(
                "admin", password=self.pw, otp=otp, confirm=True, id_from_bot=rid
            )["accounts"],
            1,
        )
        with self.assertRaises(Error):
            self.call("admin", password=self.pw, otp=otp, confirm=True, action="health")


class Http(unittest.IsolatedAsyncioTestCase):
    async def test_chunked_json_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AccountStats(Path(tmp) / "test")
            a = Accounts(db, MemoryMail())
            app = application(db, Local(), False)
            install(app, a)
            async with TestClient(TestServer(app)) as client:

                async def body():
                    yield b"{"
                    yield b"}"

                res = await client.post(
                    "/kk/v1/pair",
                    data=body(),
                    chunked=True,
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(res.status, 200)
                self.assertEqual(len((await res.json())["user_code"]), 10)

                async def oversized():
                    yield b'{"padding":"'
                    yield b"x" * 17000
                    yield b'"}'

                res = await client.post(
                    "/kk/v1/pair",
                    data=oversized(),
                    chunked=True,
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(res.status, 413)

    async def test_direct_login_accepts_identity_hint(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AccountStats(Path(tmp) / "test")
            a = Accounts(db, MemoryMail())
            app = application(db, Local(), False)
            install(app, a)
            now = db.now()
            with db.tx() as c:
                c.execute(
                    "INSERT INTO users(uid,kkid,username,state,role,created) "
                    "VALUES('a',100000001,'direct','active','user',?)",
                    (now,),
                )
                c.execute(
                    "INSERT INTO credentials VALUES('a',?)",
                    (a.ph.hash("demo-only-2026"),),
                )
                c.execute(
                    "INSERT INTO licenses(uid,license_id,status,issued,activated,"
                    "slots,features,source,comment) "
                    "VALUES('a','direct-license','active',?,?,3,'[\"stats\"]','manual','')",
                    (now, now),
                )
            identity = {
                "mode": "device_login",
                "login": "direct",
                "password": "demo-only-2026",
                "approve": True,
                "roblox": "111",
                "username": "BeeOne",
                "display": "Bee One",
                "kind": "Desktop",
                "name": "KARTA Desktop",
            }
            async with TestClient(TestServer(app)) as client:
                res = await client.post("/kk/v1/pair", json=identity)
                self.assertEqual(res.status, 200)
                self.assertTrue((await res.json())["token"].startswith("kkd_"))
                with db.tx() as c:
                    row = c.execute(
                        "SELECT roblox FROM profiles WHERE uid='a'"
                    ).fetchone()
                    self.assertEqual(row[0], "111")
                # Older native clients omit the hint and must keep working.
                legacy = {
                    key: identity[key]
                    for key in ("mode", "login", "password", "approve")
                }
                res = await client.post("/kk/v1/pair", json=legacy)
                self.assertEqual(res.status, 200)
                self.assertTrue((await res.json())["token"].startswith("kkd_"))

    async def test_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AccountStats(Path(tmp) / "test")
            a = Accounts(db, MemoryMail())
            app = application(db, Local(), False)
            install(app, a)
            async with TestClient(TestServer(app)) as client:
                res = await client.get("/kk/v1/csrf")
                self.assertIn("HttpOnly", str(res.cookies))
                self.assertIn("Secure", str(res.cookies))
                headers = {
                    "Cookie": COOKIE + "=" + res.cookies[COOKIE].value,
                    "X-CSRF": (await res.json())["csrf"],
                }
                data = dict(email="konturnayakarta@example.net", username="KonturnayaKarta", consent=True)
                path = "/kk/v1/register/start"
                self.assertEqual(
                    (await client.post(path, headers=headers, json=data)).status, 403
                )
                for bad in ({"Origin":"https://other.invalid"}, {"Origin":a.origin, "X-CSRF":"wrong"}):
                    res = await client.post(path, headers=headers | bad, json=data)
                    self.assertEqual(res.status, 403)
                headers["Origin"] = a.origin
                self.assertEqual(
                    (await client.post(path, headers=headers, json=data)).status, 200
                )
                key = a.mail.messages[-1][1].split("#")[1]
                res = await client.post(
                    "/kk/v1/register/finish",
                    headers=headers,
                    json=dict(avatar="bee3d:Baby Bee", token=key, password=secret()),
                )
                self.assertEqual(res.status, 200)
                headers.update(
                    {
                        "Cookie": COOKIE + "=" + res.cookies[COOKIE].value,
                        "X-CSRF": (await res.json())["csrf"],
                    }
                )
                res = await client.post("/kk/v1/me", headers=headers, json={})
                self.assertEqual((await res.json())["username"], "KonturnayaKarta")
                for i in range(6):
                    res = await client.post(
                        "/kk/v1/login",
                        headers=headers,
                        json={"login": "konturnayakarta", "password": "wrong"},
                    )
                    self.assertEqual(res.status, 401 if i < 5 else 429)


class Integration(unittest.TestCase):
    def test_from_email_through_telegram_to_classic_and_revocation(self):
        from kk.protocol import decode, wire

        with tempfile.TemporaryDirectory() as tmp:
            now = 1800000000
            db = AccountStats(Path(tmp) / "account.sqlite", clock=lambda: now)
            a = Accounts(db, MemoryMail())

            def register(name):
                browser, password = secret(), secret()
                a.request(
                    browser,
                    "register/start",
                    dict(username=name, email=name + "@example.org", consent=True),
                )
                token = a.mail.messages[-1][1].split("#")[1]
                cookie = a.request(
                    browser, "register/finish", dict(avatar="bee3d:Baby Bee", token=token, password=password)
                )["_cookie"]
                return cookie, password

            owner, step = register("owner")
            with db.tx() as c:
                uid = c.execute(
                    "SELECT uid FROM users WHERE username='owner'"
                ).fetchone()[0]
            a.mfa[uid] = pyotp.random_base32()
            a.bootstrap_owner(uid)
            owner = a.request(owner, "login", dict(login="owner", password=step))[
                "_cookie"
            ]
            cookie, pw = register("player")
            req = a.request(cookie, "telegram/link/start", dict(password=pw))
            a.bot(
                "123",
                "confirm",
                dict(code=req["code"], request_id=req["url"].split("=")[1]),
            )
            cookie = a.request(
                cookie, "telegram/link/finish", dict(secret=req["secret"], confirm=True)
            )["_cookie"]
            otp = pyotp.TOTP(a.mfa[uid]).at(now)
            key = a.request(
                owner,
                "admin",
                dict(
                    action="keys",
                    reason="support",
                    days=0,
                    slots=1,
                    features=["stats"],
                    password=step,
                    otp=otp,
                    confirm=True,
                ),
            )["keys"][0]
            a.request(cookie, "activate", dict(key=key))
            pid = a.request(cookie, "profiles", dict(name="Aurora"))["pid"]
            prefs = a.request(
                cookie, "stats/configure", dict(pid=pid, upload=True, auto=True)
            )
            pair = a.request("", "pair", {})
            a.request(
                cookie,
                "pair/decision",
                dict(pid=pid, approve=True, user_code=pair["user_code"], password=pw),
            )
            device = a.request("", "pair/poll", dict(device_code=pair["device_code"]))[
                "token"
            ]
            self.assertEqual(
                a.request("", "device", dict(token=device))["profile"], "Aurora"
            )
            with self.assertRaises(Error):
                a.request(device, "me", {})
            raw = wire("partial", now, prefs["rev"])
            self.assertEqual(db.accept(db.token(device), raw, decode(raw)), "queued")
            self.assertIsNotNone(a.bot("123", "stats", dict(pid=pid))["summary"])
            now += 30
            a.request(
                owner,
                "admin",
                dict(
                    action="block",
                    target="player",
                    reason="support",
                    password=step,
                    otp=pyotp.TOTP(a.mfa[uid]).at(now),
                    confirm=True,
                ),
            )
            self.assertIsNone(db.take())
            with self.assertRaises(Error):
                db.token(device)
            with self.assertRaises(Error):
                a.request(cookie, "me", {})
            with db.tx() as c:
                dump = "".join(c.iterdump())
                for value in (
                    pw,
                    step,
                    device,
                    cookie,
                    owner,
                    key,
                    pair["device_code"],
                ):
                    self.assertNotIn(value, dump)
