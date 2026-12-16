import tempfile
import unittest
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
            "register/start", username="Atlas", email="Test@example.org", consent=True
        )
        token = self.mail.messages[-1][1].split("#")[1]
        self.call("register/finish", token=token, password=self.pw)
        with self.assertRaises(Error):
            self.call("register/finish", token=token, password=self.pw)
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
            self.call("login", login="atlas", password=self.pw)
        self.call("login", login=u["email"], password=new)
        self.assertIsNone(self.call("me")["telegram"])
        self.call("deletion", confirm=True, password=new)
        with self.assertRaises(Error):
            self.call("me")

    def test_sessions(self):
        self.register()
        first = self.cookie
        self.cookie = secret()
        self.call("login", login="atlas", password=self.pw)
        sid = next(x["sid"] for x in self.call("me")["sessions"] if not x["current"])
        self.call("sessions/revoke", sid=sid)
        with self.assertRaises(Error):
            self.a.request(first, "me", {})
        self.call("password", password=self.pw, new_password=secret())
        with self.assertRaises(Error):
            self.call("me")

    def test_mfa(self):
        self.register()
        self.tg("link")
        with self.db.tx() as c:
            uid = c.execute("SELECT uid FROM users").fetchone()[0]
        self.a.mfa[uid] = pyotp.random_base32()
        self.a.bootstrap_owner(uid)
        self.call("login", login="atlas", password=self.pw)
        rid = self.a.bot("77", "admin", dict(action="health"))["url"].split("#")[1]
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
                data = dict(email="atlas@example.net", username="atlas", consent=True)
                path = "/kk/v1/register/start"
                self.assertEqual(
                    (await client.post(path, headers=headers, json=data)).status, 403
                )
                headers["Origin"] = a.origin
                self.assertEqual(
                    (await client.post(path, headers=headers, json=data)).status, 200
                )
                key = a.mail.messages[-1][1].split("#")[1]
                res = await client.post(
                    "/kk/v1/register/finish",
                    headers=headers,
                    json=dict(token=key, password=secret()),
                )
                self.assertEqual(res.status, 200)
                headers.update(
                    {
                        "Cookie": COOKIE + "=" + res.cookies[COOKIE].value,
                        "X-CSRF": (await res.json())["csrf"],
                    }
                )
                res = await client.post("/kk/v1/me", headers=headers, json={})
                self.assertEqual((await res.json())["username"], "atlas")
                for i in range(6):
                    res = await client.post(
                        "/kk/v1/login",
                        headers=headers,
                        json={"login": "atlas", "password": "wrong"},
                    )
                    self.assertEqual(res.status, 401 if i < 5 else 429)
