import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pyotp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from kk import accounts, cabinet
from kk.storage import Store


class ReleaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_owner_lifecycle(self):
        with tempfile.TemporaryDirectory() as root:
            now = 1800000000
            db = Store(Path(root) / "test.sqlite", [], clock=lambda: now)
            accounts.migrate(db)
            seed = pyotp.random_base32()
            api = accounts.Accounts(db, None, mfa={"owner": seed})
            auth = {}
            with db.tx() as c:
                for i, role in enumerate(("owner", "admin", "user"), 1):
                    c.execute("INSERT INTO users(uid,kkid,state,role,created) VALUES(?,?,'active',?,?)",
                              (role, i, role, now))
                    c.execute("INSERT INTO credentials VALUES(?,?)", (role, api.ph.hash("test")))
                    cookie = accounts.issue(c, role, "", now)["_cookie"]
                    auth[role] = {"Cookie": cabinet.COOKIE + "=" + cookie, "Origin": api.origin,
                                  "X-CSRF": accounts.hashed("csrf:" + cookie)}
            app = web.Application()
            dist = Path(root) / "w1"
            dist.mkdir()
            (dist / "index.html").touch()
            with patch.dict(os.environ, KK_WEBSITE_W1="1"), patch.object(cabinet, "WEB", Path(root)/"web"):
                cabinet.install(app, api)
            async with TestClient(TestServer(app)) as client:
                write = "/kk/v1/scripts/write"
                data = dict(label="Example", release="-- тест\nreturn 1", action="create",
                            confirm=True, password="test", otp=pyotp.TOTP(seed).at(now))

                async def post(expected, role="owner", **changes):
                    response = await client.post(write, headers=auth[role], json={**data, **changes})
                    result = await response.json()
                    self.assertEqual(response.status, expected, result)
                    return result

                for role in ("admin", "user"):
                    await post(403, role)
                    self.assertEqual((await client.post("/kk/v1/scripts/list", headers=auth[role], json={})).status, 403)
                self.assertEqual((await client.post(write, json=data)).status, 403)
                await post(401, password="wrong")
                await post(403, otp="bad")
                await post(413, release="a" * 2097153)
                item, = (await post(200))["items"]
                self.assertNotIn("release", item)
                path = "/kk/releases/" + item["id"] + ".lua"
                response = await client.get(path)
                self.assertEqual(await response.text(), data["release"])
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                await post(403)
                now += 30
                data.update(id=item["id"], revision=item["revision"], action="replace",
                            release="return 2", otp=pyotp.TOTP(seed).at(now))
                updated, = (await post(200))["items"]
                self.assertEqual(await (await client.get(path)).text(), "return 2")
                now += 30
                data.update(action="delete", otp=pyotp.TOTP(seed).at(now))
                await post(409)
                await post(200, revision=updated["revision"])
                self.assertEqual((await client.get(path)).status, 404)
