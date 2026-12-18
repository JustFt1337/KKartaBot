"""Closed-beta flow over the real aiohttp cabinet, SQLite and renderer.

The mail transport is the bounded in-process MemoryMail and Telegram is not
involved. This is local HTTP coverage, not a claim about Resend, Telegram,
Cloudflare or Bothost availability.
"""

import tempfile
import unittest
from pathlib import Path

import pyotp
from aiohttp.test_utils import TestClient, TestServer

from kk.account_stats import AccountStats
from kk.accounts import Accounts, secret
from kk.api import application
from kk.cabinet import COOKIE, MemoryMail, install
from kk.pipeline import Local
from kk.protocol import wire


class BetaEndToEnd(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.now = 1800000000
        self.db = AccountStats(
            Path(self.folder.name) / "beta.sqlite", clock=lambda: self.now
        )
        self.mail = MemoryMail()
        self.accounts = Accounts(self.db, self.mail)
        self.app = application(self.db, Local(), False)
        install(self.app, self.accounts)
        self.client = TestClient(TestServer(self.app))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()

    def clear_jar(self):
        jar = getattr(self.client.session, "cookie_jar", None)
        if jar is not None:
            jar.clear()

    async def browser(self):
        self.clear_jar()
        result = await self.client.get("/kk/v1/csrf")
        self.assertEqual(result.status, 200)
        self.clear_jar()
        return {
            "cookie": result.cookies[COOKIE].value,
            "csrf": (await result.json())["csrf"],
        }

    async def post(self, op, data=None, browser=None, token=None):
        self.clear_jar()
        headers = {}
        if browser is not None:
            headers["Cookie"] = COOKIE + "=" + browser["cookie"]
            headers["X-CSRF"] = browser["csrf"]
            headers["Origin"] = self.accounts.origin
        if token:
            headers["Authorization"] = "Bearer " + token
        result = await self.client.post(
            "/kk/v1/" + op, json=data or {}, headers=headers
        )
        body = await result.json()
        self.clear_jar()
        if browser is not None:
            updated = result.cookies.get(COOKIE)
            if updated is not None:
                browser["cookie"] = updated.value
            if body.get("csrf"):
                browser["csrf"] = body["csrf"]
        return result.status, body

    async def register(self, browser, username, email, password):
        status, _ = await self.post(
            "register/start",
            dict(email=email, username=username, consent=True),
            browser,
        )
        self.assertEqual(status, 200)
        link = self.mail.messages[-1][1]
        self.assertTrue(link.startswith(self.accounts.origin + "/verify#"))
        status, _ = await self.post(
            "register/finish",
            dict(avatar="bee3d:Baby Bee", token=link.split("#", 1)[1], password=password),
            browser,
        )
        self.assertEqual(status, 200)

    async def call_admin(self, browser, action, **fields):
        otp = pyotp.TOTP(self.owner_seed).at(self.now)
        payload = dict(
            action=action,
            reason="support",
            confirm=True,
            password=self.owner_password,
            otp=otp,
        )
        payload.update(fields)
        status, body = await self.post("admin", payload, browser)
        # Every administrative call consumes the current 30-second TOTP step.
        self.now += 30
        return status, body

    async def pair(self, tester_browser, pid, password):
        status, challenge = await self.post("pair", {})
        self.assertEqual(status, 200)
        status, inspection = await self.post(
            "pair/inspect", dict(user_code=challenge["user_code"]), tester_browser
        )
        self.assertEqual(status, 200)
        self.assertIn(pid, [x["pid"] for x in inspection["profiles"]])
        status, _ = await self.post(
            "pair/decision",
            dict(
                user_code=challenge["user_code"],
                pid=pid,
                approve=True,
                name="Beta device",
                password=password,
            ),
            tester_browser,
        )
        self.assertEqual(status, 200)
        status, issued = await self.post(
            "pair/poll", dict(device_code=challenge["device_code"])
        )
        self.assertEqual(status, 200)
        return issued["token"]

    async def test_batch_keys_profile_pair_stats_revoke_and_direct_grant(self):
        owner = await self.browser()
        self.owner_password = secret()
        await self.register(
            owner, "owner", "owner@example.org", self.owner_password
        )
        with self.db.tx() as c:
            self.owner_uid = c.execute(
                "SELECT uid FROM users WHERE username='owner'"
            ).fetchone()[0]
        self.owner_seed = pyotp.random_base32()
        self.accounts.mfa[self.owner_uid] = self.owner_seed
        self.accounts.bootstrap_owner(self.owner_uid)
        status, _ = await self.post(
            "login",
            dict(login="owner", password=self.owner_password),
            owner,
        )
        self.assertEqual(status, 200)
        status, me = await self.post("me", {}, owner)
        self.assertEqual(status, 200)
        self.assertEqual(me["role"], "owner")
        self.assertIn("Founder", me["badges"])

        status, batch = await self.call_admin(
            owner,
            "keys",
            count=10,
            days=30,
            slots=3,
            uses=1,
            valid=30,
            features=["stats", "diagnostics"],
            badge="Beta Tester",
            comment="Closed beta",
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(batch["keys"]), 10)
        self.assertEqual(len(set(batch["keys"])), 10)
        self.assertEqual(batch["badge"], "Beta Tester")
        key = batch["keys"][0]

        tester = await self.browser()
        tester_password = secret()
        await self.register(
            tester, "tester", "tester@example.org", tester_password
        )
        status, _ = await self.post("activate", {"key": key}, tester)
        self.assertEqual(status, 200)
        status, me = await self.post("me", {}, tester)
        self.assertEqual(me["license"]["slots"], 3)
        self.assertIn("Beta Tester", me["badges"])

        status, first = await self.post(
            "profiles",
            dict(name="Aurora", roblox="123456789"),
            tester,
        )
        self.assertEqual(status, 200)
        pid = first["pid"]
        status, _ = await self.post(
            "profiles/edit",
            dict(pid=pid, name="Nova", roblox="987654321"),
            tester,
        )
        self.assertEqual(status, 200)
        for name in ("Borealis", "Cinder"):
            status, _ = await self.post(
                "profiles", dict(name=name), tester
            )
            self.assertEqual(status, 200)
        status, limit = await self.post(
            "profiles", dict(name="Overflow"), tester
        )
        self.assertEqual(status, 409)
        self.assertEqual(limit["error"], "limit")

        token = await self.pair(tester, pid, tester_password)
        status, device = await self.post("device", {}, token=token)
        self.assertEqual(status, 200)
        self.assertEqual(device["username"], "tester")
        self.assertEqual(device["profile"], "Nova")
        self.assertEqual(device["used"], 3)
        self.assertIn("Beta Tester", device["badges"])

        status, prefs = await self.post(
            "stats/configure",
            dict(pid=pid, upload=True, auto=False),
            tester,
        )
        self.assertEqual(status, 200)
        raw = wire("partial", self.now, prefs["rev"])
        self.clear_jar()
        status = (
            await self.client.post(
                "/kk/stats",
                data=raw,
                headers={
                    "Authorization": "Bearer " + token,
                    "Content-Type": "application/json",
                },
            )
        ).status
        self.assertEqual(status, 202)
        status, latest = await self.post("stats", {"pid": pid}, tester)
        self.assertEqual(status, 200)
        self.assertIsNotNone(latest["summary"])
        self.assertEqual(latest["summary"]["balance"], 75)

        with self.db.tx() as c:
            tester_uid = c.execute(
                "SELECT uid FROM users WHERE username='tester'"
            ).fetchone()[0]
            dump = "".join(c.iterdump())
            self.assertNotIn(key, dump)
        status, listed = await self.call_admin(owner, "list_keys")
        self.assertEqual(status, 200)
        used = next(
            item
            for item in listed["keys"]
            if item["batch"] == batch["batch"] and item["activated"]
        )
        self.assertEqual(used["status"], "used")
        self.assertEqual(used["activated"], 1)
        self.assertEqual(used["history"][0]["account"]["username"], "tester")

        status, me = await self.post("me", {}, tester)
        did = me["devices"][0]["did"]
        status, _ = await self.post("revoke", dict(did=did), tester)
        self.assertEqual(status, 200)
        status, revoked = await self.post("device", {}, token=token)
        self.assertEqual(status, 401)
        self.assertEqual(revoked["error"], "device_revoked")

        second = await self.pair(tester, pid, tester_password)
        status, device = await self.post("device", {}, token=second)
        self.assertEqual(status, 200)
        self.assertEqual(device["used"], 3)
        self.assertEqual(device["free"], 0)
        self.assertEqual(device["profile_id"], pid)
        self.assertNotIn(second, str(device))
        self.assertEqual((await self.post("device/logout", {}, token=second))[0], 200)
        self.assertEqual((await self.post("device", {}, token=second))[0], 401)
        second = await self.pair(tester, pid, tester_password)
        self.assertEqual((await self.post("device", {}, token=second))[0], 200)

        status, me = await self.post("me", {}, tester)
        status, _ = await self.call_admin(
            owner, "revoke", uid=tester_uid, rev=me["license"]["rev"]
        )
        self.assertEqual(status, 200)
        status, body = await self.post("device", {}, token=second)
        self.assertEqual(status, 403)
        self.assertEqual(body["error"], "license_revoked")
        status, me = await self.post("me", {}, tester)
        self.assertEqual(me["license"]["status"], "revoked")
        status, _ = await self.call_admin(
            owner, "restore", uid=tester_uid, rev=me["license"]["rev"]
        )
        self.assertEqual(status, 200)
        status, body = await self.post("device", {}, token=second)
        self.assertEqual(status, 401)
        self.assertEqual(body["error"], "device_revoked")

        other = await self.browser()
        await self.register(
            other, "second", "second@example.org", secret()
        )
        status, me = await self.post("me", {}, other)
        kkid = str(me["kkid"])
        status, found = await self.call_admin(owner, "search", target=kkid)
        self.assertEqual(status, 200)
        self.assertEqual(len(found["users"]), 1)
        recipient = found["users"][0]
        self.assertEqual(recipient["username"], "second")
        status, _ = await self.call_admin(
            owner,
            "grant",
            uid=recipient["uid"],
            days=30,
            slots=1,
            features=["stats"],
            badge="Beta Tester",
            comment="Direct grant",
            rev=0,
        )
        self.assertEqual(status, 200)
        status, me = await self.post("me", {}, other)
        self.assertEqual(me["license"]["slots"], 1)
        self.assertIn("Beta Tester", me["badges"])
        # Another account cannot address the first tester's profile.
        status, denied = await self.post("stats", {"pid": pid}, other)
        self.assertEqual(status, 403)
        self.assertEqual(denied["error"], "profile")

        status, overview = await self.call_admin(owner, "overview")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(overview["counts"]["testers"], 2)
        self.assertEqual(overview["counts"]["devices"], 0)



    async def test_revocation_between_pair_inspection_and_approval(self):
        owner, tester = await self.browser(), await self.browser()
        self.owner_password, password = secret(), secret()
        await self.register(owner, "owner", "owner@example.org", self.owner_password)
        await self.register(tester, "tester", "tester@example.org", password)
        with self.db.tx() as c:
            uid = c.execute("SELECT uid FROM users WHERE username='owner'").fetchone()[0]
            target = c.execute("SELECT uid FROM users WHERE username='tester'").fetchone()[0]
        self.owner_seed = pyotp.random_base32()
        self.accounts.mfa[uid] = self.owner_seed
        self.accounts.bootstrap_owner(uid)
        self.assertEqual((await self.post("login", dict(login="owner", password=self.owner_password), owner))[0], 200)
        status, _ = await self.call_admin(owner, "grant", uid=target, rev=0, days=2, slots=1, features=["stats"])
        self.assertEqual(status, 200)
        status, profile = await self.post("profiles", dict(name="Test"), tester)
        self.assertEqual(status, 200)
        _, pair = await self.post("pair")
        data = dict(user_code=pair["user_code"])
        self.assertEqual((await self.post("pair/inspect", data, tester))[0], 200)
        _, me = await self.post("me", {}, tester)
        status, _ = await self.call_admin(owner, "revoke", uid=target, rev=me["license"]["rev"])
        self.assertEqual(status, 200)
        status, result = await self.post("pair/decision", dict(data, approve=True, name="Test", pid=profile["pid"], password=password), tester)
        self.assertNotEqual(status, 200)
        self.assertNotIn("token", result)
        _, result = await self.post("pair/poll", dict(device_code=pair["device_code"]))
        self.assertNotIn("token", result)
        before = tester.copy()
        self.assertEqual((await self.post("logout-all", dict(password=password), tester))[0], 200)
        self.assertEqual((await self.post("me", {}, before))[0], 401)


if __name__ == "__main__":
    unittest.main()
