import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from kk.accounts import migrate
from kk.protocol import Error
from kk.rights import dispatch, DAY
from kk.storage import Store


class Rights(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.now = 1000000
        self.db = Store(Path(folder.name) / "test", [], clock=lambda: self.now)
        migrate(self.db)
        with self.db.tx() as c:
            for n, (name, role) in enumerate(
                [("root", "owner"), ("mod", "moderator"), ("a", "user"), ("b", "user")]
            ):
                c.execute(
                    "INSERT INTO users(uid,kkid,username,state,role,created) VALUES(?,?,?,'active',?,?)",
                    (name, n, name, role, self.now),
                )

    def call(self, uid, op, **d):
        with self.db.tx() as c:
            return dispatch(c, uid, op, d, self.now)

    def admin(self, action, **d):
        return self.call(
            "root", "admin", action=action, confirm=True, reason="support", **d
        )

    def admin_payload(self, action, **d):
        # `call` already owns the actor uid keyword; this helper exercises the
        # immutable-recipient API field with the same dispatch entry point.
        with self.db.tx() as c:
            return dispatch(
                c,
                "root",
                "admin",
                dict(action=action, confirm=True, reason="support", **d),
                self.now,
            )

    def grant(self, days=1, slots=1):
        self.admin(
            "grant", target="a", days=days, slots=slots, features=["stats"], rev=0
        )

    def connect(self, pid):
        pair = self.call(None, "pair")
        key = dict(device_code=pair["device_code"])
        self.assertTrue(self.call(None, "pair/poll", **key)["pending"])
        self.call(
            "a", "pair/decision", user_code=pair["user_code"], pid=pid, approve=True
        )
        token = self.call(None, "pair/poll", **key)["token"]
        self.assertRaises(Error, self.call, None, "pair/poll", **key)
        self.call(None, "device", token=token)
        return token

    def test_native_device_login(self):
        from kk.accounts import Accounts
        app = Accounts(self.db, None)
        self.grant(days=120, slots=2)
        with self.db.tx() as c:
            c.execute("INSERT INTO credentials VALUES(?,?)", ("a", app.ph.hash("demo-only-2026")))
        data = dict(mode="device_login", login="a", password="demo-only-2026", approve=True)
        self.assertRaises(Error, app.request, "", "pair", data)
        self.call("a", "profiles", name="One")
        self.assertRaises(Error, app.request, "", "pair", dict(data, password="wrong"))
        result = app.request("", "pair", data)
        self.assertEqual(set(result), {"token"})
        self.call(None, "device", **result)
        for _ in range(3):
            self.now += 20 * DAY
            self.call(None, "device", **result)
        self.call(None, "device/logout", **result)
        self.assertRaises(Error, self.call, None, "device", **result)
        self.call("a", "profiles", name="Two")
        self.assertRaises(Error, app.request, "", "pair", data)

    def test_native_device_login_creates_roblox_profiles(self):
        from kk.accounts import Accounts
        app = Accounts(self.db, None)
        self.grant(days=120, slots=3)
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO credentials VALUES(?,?)",
                ("a", app.ph.hash("demo-only-2026")),
            )
        base = dict(
            mode="device_login", login="a", password="demo-only-2026",
            approve=True, username="BeeOne", display="Bee One", kind="Desktop",
            roblox="111",
        )
        first = app.request("", "pair", base)
        first_device = self.call(None, "device", **first)
        profiles = self.call("a", "me")["profiles"]
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0]["roblox"], "111")
        self.assertEqual(first_device["profile_id"], profiles[0]["pid"])

        second = app.request("", "pair", dict(base, username="BeeTwo", display="Bee Two", roblox="222"))
        second_device = self.call(None, "device", **second)
        profiles = self.call("a", "me")["profiles"]
        self.assertEqual(len(profiles), 2)
        self.assertNotEqual(first_device["profile_id"], second_device["profile_id"])
        self.assertEqual(
            {p["roblox"] for p in profiles}, {"111", "222"}
        )

        # The same Roblox account selects its existing profile instead of taking
        # another license slot.
        again = app.request("", "pair", base)
        self.assertEqual(
            self.call(None, "device", **again)["profile_id"],
            first_device["profile_id"],
        )
        self.assertEqual(len(self.call("a", "me")["profiles"]), 2)

    def race(self, fn):
        def attempt(n):
            try:
                fn(n)
                return n
            except Error as ex:
                self.assertEqual(ex.status, 409)

        with ThreadPoolExecutor(2) as pool:
            result = [n for n in pool.map(attempt, ["a", "b"]) if n]
        self.assertEqual(len(result), 1)
        return result[0]

    def test_key(self):
        key = self.admin("keys", days=1, slots=1, features=["stats"])["keys"][0]
        uid = self.race(lambda x: self.call(x, "activate", key=key))
        self.now += 10
        self.call(uid, "activate", key=key)
        self.assertEqual(self.call(uid, "me")["license"]["rev"], 1)
        with self.db.tx() as c:
            self.assertNotIn(key, "".join(c.iterdump()))

    def test_limit_and_isolation(self):
        self.grant(0)
        self.race(lambda name: self.call("a", "profiles", name=name))
        pid = self.call("a", "me")["profiles"][0]["pid"]
        self.admin("limit", target="a", slots=2, rev=1)
        self.now += 1
        other = self.call("a", "profiles", name="other")["pid"]
        self.assertRaises(Error, self.call, "b", "assign", pids=[pid])
        x, y = self.connect(pid), self.connect(other)
        self.admin("limit", target="a", slots=1, rev=2)
        self.assertIsNone(self.call(None, "device", token=x)["license"]["ends"])
        self.assertRaises(Error, self.call, None, "device", token=y)
        self.call("a", "assign", pids=[other])
        self.assertRaises(Error, self.call, None, "device", token=x)
        self.assertEqual(len(self.call("a", "me")["profiles"]), 2)

    def test_reconnect(self):
        self.grant()
        pid = self.call("a", "profiles", name="test")["pid"]
        x = self.connect(pid)
        did = self.call("a", "me")["devices"][0]["did"]
        y = self.connect(pid)
        self.assertRaises(Error, self.call, "b", "revoke", did=did)
        self.call("a", "revoke", did=did)
        self.assertRaises(Error, self.call, None, "device", token=x)
        self.admin("extend", target="a", days=2, rev=1)
        self.now += DAY
        self.call(None, "device", token=y)
        self.admin("revoke", target="a", rev=2)
        with self.assertRaises(Error) as revoked:
            self.call(None, "device", token=y)
        self.assertEqual(revoked.exception.reason, "license_revoked")
        self.admin("restore", target="a", rev=3)
        self.assertRaises(Error, self.call, None, "device", token=y)

    def test_expired_license_extension_and_reconnect(self):
        self.grant(days=1)
        pid = self.call("a", "profiles", name="expiring")["pid"]
        token = self.connect(pid)
        self.now += DAY + 1
        with self.assertRaises(Error) as expired:
            self.call(None, "device", token=token)
        self.assertEqual(expired.exception.reason, "license_expired")
        self.assertEqual(
            self.call("a", "me")["license"]["status"], "expired"
        )
        self.admin("extend", target="a", days=1, rev=1)
        data = self.call(None, "device", token=token)
        self.assertEqual(data["profile"], "expiring")
        self.assertEqual(len(self.call("a", "me")["profiles"]), 1)

    def test_roles(self):
        self.assertRaises(
            Error,
            self.call,
            "mod",
            "admin",
            action="grant",
            target="a",
            confirm=True,
            reason="support",
            days=1,
            slots=1,
            features=["stats"],
            rev=0,
        )
        self.admin("badge", target="a", badge="Moderator")
        self.assertRaises(Error, self.call, "a", "admin", action="health")
        self.admin("block", target="a")
        self.assertRaises(Error, self.call, "a", "me")
        self.admin("unblock", target="a")
        self.assertEqual(self.call("a", "me")["badges"], ["Moderator"])

    def test_trial(self):
        self.admin(
            "trial", enabled=True, condition="any", days=2, slots=1, features=["stats"]
        )
        self.call("a", "trial")
        self.now += 2 * DAY
        self.assertEqual(self.call("a", "me")["license"]["status"], "expired")
        self.assertRaises(Error, self.call, "a", "trial")
        self.assertRaises(Error, self.call, "a", "profiles", name="x")

    def test_pair_create_last_slot(self):
        self.grant()
        attempts = {name: self.call(None, "pair") for name in ("a", "b")}

        def decide(name):
            self.call(
                "a",
                "pair/decision",
                approve=True,
                user_code=attempts[name]["user_code"],
                new_profile=name,
            )

        winner = self.race(decide)
        loser = attempts["a" if winner == "b" else "b"]
        choices = self.call("a", "pair/inspect", user_code=loser["user_code"])
        self.assertEqual(choices["free"], 0)
        self.assertEqual(len(choices["profiles"]), 1)
        self.call(
            "a",
            "pair/decision",
            user_code=loser["user_code"],
            pid=choices["profiles"][0]["pid"],
            approve=True,
        )
        for attempt in attempts.values():
            device = self.call(None, "pair/poll", device_code=attempt["device_code"])
            info = self.call(None, "device", **device)
            self.assertEqual(info["used"], 1)
            self.assertEqual(info["role"], "user")

    def test_pair_expiry_cancellation_and_no_hidden_creation(self):
        self.grant()
        challenge = self.call(None, "pair")
        data = dict(
            user_code=challenge["user_code"], approve=True, new_profile="partial"
        )
        with self.assertRaises(Error):
            self.call("a", "pair/decision", **data, name=" ")
        self.assertEqual(self.call("a", "me")["profiles"], [])
        self.call(None, "pair/poll", device_code=challenge["device_code"], cancel=True)
        with self.assertRaises(Error):
            self.call("a", "pair/decision", **data)
        self.now += DAY
        pair = self.call(None, "pair")
        with self.assertRaises(Error):
            self.call(
                "a",
                "pair/decision",
                user_code=pair["user_code"],
                approve=True,
                new_profile="blocked",
            )
        self.assertEqual(self.call("a", "me")["profiles"], [])

    def test_replace_only_selected_profile_session_at_exchange(self):
        self.grant(slots=2)

        def start(rid, replace=None):
            pair = self.call(None, "pair", username="Bee"+rid, roblox=rid, kind="Desktop")
            code = dict(user_code=pair["user_code"])
            view = self.call("a", "pair/inspect", **code)
            self.call("a", "pair/decision", **code, approve=True, target=view["target"]["name"], replace=replace)
            return pair["device_code"], view["replacements"]

        def redeem(secret):
            return self.call(None, "pair/poll", device_code=secret)

        old = redeem(start("10")[0])
        self.call(None, "device", **old)
        did = self.call("a", "me")["devices"][0]["did"]
        sibling = redeem(start("10")[0])
        self.call(None, "device", **sibling)
        self.assertRaises(Error, start, "11", did)
        secret, options = start("10", did)
        self.assertIn(did, options)
        stale, _ = start("10", did)
        self.assertEqual(self.call(None, "device", **old)["used"], 1)
        fresh = redeem(secret)
        self.assertRaises(Error, redeem, stale)
        self.assertRaises(Error, self.call, None, "device", **old)
        for grant in (fresh, sibling):
            self.assertEqual(self.call(None, "device", **grant)["used"], 1)
        self.assertEqual(len(self.call("a", "me")["devices"]), 2)

    def test_explicit_replacement_preserves_only_active_consented_run(self):
        from unittest.mock import patch
        from kk import telemetry
        from tests.test_telemetry import opening, batch, prefs

        def connect(replace=None):
            pair=self.call(None,"pair",username="Bee10",roblox="10",kind="Desktop")
            code=dict(user_code=pair["user_code"])
            view=self.call("a","pair/inspect",**code)
            self.call("a","pair/decision",**code,approve=True,target=view["target"]["name"],replace=replace)
            token=self.call(None,"pair/poll",device_code=pair["device_code"])["token"]
            self.call(None,"device",token=token)
            return token

        with patch.dict("os.environ",KK_MODE="local",KK_W2_LAB="1"):
            self.grant()
            old=connect()
            did=self.call("a","me")["devices"][0]["did"]
            with self.db.tx() as c:
                pid=c.execute("SELECT pid FROM devices WHERE did=?",(did,)).fetchone()[0]
                telemetry.owner(c,"a","consent",prefs(pid,diagnostics=False,inventory=False),self.now)
                sid=telemetry.ingest(c,old,"sessions",opening(),self.now)["sid"]
                d=batch(sid,1,(0,"12"))
                telemetry.ingest(c,old,"batches",d,self.now)
            fresh=connect(did)
            with self.db.tx() as c:
                self.assertEqual(telemetry.ingest(c,fresh,"sessions",opening(),self.now)["sid"],sid)
                self.assertTrue(telemetry.ingest(c,fresh,"batches",d,self.now)["duplicate"])
                with self.assertRaises(Error):
                    telemetry.ingest(c,old,"permissions",dict(schema=1),self.now)
                c.execute("DELETE FROM devices WHERE pid=?",(pid,))
                self.assertIsNotNone(c.execute("SELECT ended FROM w_session WHERE sid=?",(sid,)).fetchone()[0])

    def test_session_groups_and_identity(self):
        self.grant(slots=4)

        def connect(rid, name, group=None):
            pair = self.call(None, "pair", username=name, roblox=rid, kind="Desktop")
            code = dict(user_code=pair["user_code"])
            target = self.call("a", "pair/inspect", **code)["target"]
            self.call("a", "pair/decision", **code, approve=True, target=target["name"], group=group)
            return self.call(None, "pair/poll", device_code=pair["device_code"])

        with ThreadPoolExecutor(2) as pool:
            first, second = list(pool.map(lambda _: connect("10", "Bee"), range(2)))
        self.assertEqual(self.call(None, "device", **first)["used"], 1)
        self.assertEqual(self.call(None, "device", **second)["used"], 1)
        record = self.call("a","me")["devices"][0]
        self.call("a", "profiles", name="Bee · 11")
        third = connect("11", "bee", record["group"])
        self.assertEqual(self.call(None, "device", **third)["profile"], "bee · 11 #2")
        self.call("a", "devices/edit", did=record["did"], name="Laptop")
        self.assertEqual(self.call(None, "device", **third)["device"], "Laptop")
        changed = connect("10", "NewName")
        self.assertEqual(self.call(None, "device", **changed)["profile"], "Bee")
        self.assertRaises(Error, connect, "10", "Bee", "g" + "0"*20 + "-")

    def test_native_existing_unbound_profile(self):
        self.grant()
        pid = self.call("a", "profiles", name="BeeTest")["pid"]
        pair = self.call(None, "pair", username="beetest", roblox="123", kind="Touch")
        code = dict(user_code=pair["user_code"])
        view = self.call("a", "pair/inspect", **code)
        self.assertTrue(view["target"]["bind"])
        decision = dict(**code, approve=True, target="BeeTest")
        self.assertRaises(Error, self.call, "a", "pair/decision", **decision)
        self.call("a", "pair/decision", bind=pid, **decision)
        profiles = self.call("a", "me")["profiles"]
        self.assertEqual([(p["pid"], p["roblox"]) for p in profiles], [(pid, "123")])

    def test_native_returning_browser(self):
        from kk.accounts import Accounts, secret
        from kk.cabinet import MemoryMail

        self.grant(slots=100)
        account = Accounts(self.db, MemoryMail())
        password = secret()
        with self.db.tx() as c:
            c.execute("UPDATE users SET username='JustFt' WHERE uid='a'")
            c.execute("INSERT INTO credentials VALUES(?,?)", ("a", account.ph.hash(password)))
        cookie = account.request(secret(), "login", dict(login="JustFt", password=password))["_cookie"]

        def connect():
            pair = self.call(None, "pair", username="BeeTest", roblox="123",
                             display="Bee", kind="Touch", name="KARTA · Touch")
            code = dict(user_code=pair["user_code"])
            view = account.request(cookie, "pair/inspect", dict(**code, continue_session=True))
            decision = dict(**code, pair_ticket=view["pair_ticket"], approve=True,
                            target=view["target"]["name"])
            with self.assertRaises(Error):
                account.request(secret(), "pair/decision", decision)
            account.request(cookie, "pair/decision", decision)
            with self.assertRaises(Error):
                account.request(cookie, "pair/decision", decision)
            grant = self.call(None, "pair/poll", device_code=pair["device_code"])
            data = self.call(None, "device", **grant)
            self.assertEqual((data["roblox"], data["used"], data["free"]), ("123", 1, 99))
            return grant

        old = connect()
        did = self.call("a", "me")["devices"][0]["did"]
        with self.assertRaises(Error):
            self.call("b", "devices/edit", did=did, name="Other")
        self.call("a", "devices/edit", did=did, name="Home")
        new = connect()
        self.assertEqual(self.call(None, "device", **old)["device"], "Home")
        self.assertEqual(self.call(None, "device", **new)["device"], "KARTA · Touch")
        self.assertEqual(len(self.call("a", "me")["devices"]), 2)
        self.call("a", "revoke", did=did)
        self.assertRaises(Error, self.call, None, "device", **old)
        self.assertEqual(self.call(None, "device", **new)["used"], 1)
        self.call(None, "device/logout", **new)
        self.assertRaises(Error, self.call, None, "device", **new)

        active = connect()
        with self.db.tx() as c:
            c.execute("UPDATE users SET state='blocked' WHERE uid='a'")
        self.assertRaises(Error, self.call, None, "device", **active)
        with self.db.tx() as c:
            c.execute("UPDATE users SET state='active' WHERE uid='a'")
        account.request(cookie, "password", dict(password=password, new_password=secret()))
        self.assertRaises(Error, self.call, None, "device", **active)
        self.assertRaises(Error, account.request, cookie, "me", {})

    def test_scoped_login_confirmation(self):
        from kk.accounts import Accounts, secret
        from kk.cabinet import MemoryMail

        account = Accounts(self.db, MemoryMail())
        self.grant()
        password = secret()
        with self.db.tx() as c:
            c.execute(
                "INSERT INTO credentials VALUES(?,?)", ("a", account.ph.hash(password))
            )
        pair = self.call(None, "pair")
        other = self.call(None, "pair")

        def login(code):
            return account.request(
                secret(), "login", dict(login="a", password=password, user_code=code)
            )

        auth = login(pair["user_code"])
        other_session = login(pair["user_code"])
        decision = dict(
            pair_ticket=auth["pair_ticket"],
            approve=True,
            user_code=pair["user_code"],
            new_profile="one",
        )

        def approve(session, **changes):
            return account.request(
                session["_cookie"], "pair/decision", decision | changes
            )

        with self.assertRaises(Error):
            approve(other_session)
        with self.assertRaises(Error):
            approve(auth, user_code=other["user_code"])
        with self.assertRaises(Error):
            approve(auth, pair_ticket=secret())
        self.assertEqual(self.call("a", "me")["profiles"], [])
        approve(auth)
        with self.assertRaises(Error):
            approve(auth)
        with self.db.tx() as c:
            dump = "".join(c.iterdump())
            for value in (
                pair["device_code"],
                auth["pair_ticket"],
                other_session["pair_ticket"],
                password,
            ):
                self.assertNotIn(value, dump)
        expiring = login(other["user_code"])
        self.now += 300
        with self.assertRaises(Error) as err:
            approve(
                expiring,
                pair_ticket=expiring["pair_ticket"],
                user_code=other["user_code"],
            )
        self.assertEqual(err.exception.reason, "confirm_password")

    def test_missing_stats_feature(self):
        self.admin("grant", target="a", days=1, slots=1, features=[], rev=0)
        pair = self.call(None, "pair")
        preview = self.call("a", "pair/inspect", user_code=pair["user_code"])
        self.assertEqual(preview["scopes"], [])
        pid = self.call("a", "profiles", name="A")["pid"]
        token = self.connect(pid)
        self.assertEqual(
            self.call(None, "device", token=token)["license"]["features"], []
        )
        from kk.account_stats import AccountStats

        self.assertRaises(
            Error, AccountStats(self.db.path, clock=lambda: self.now).token, token
        )

    def test_beta_preset_batch_badge_and_overview(self):
        from kk.rights import PRESETS

        preset = PRESETS["beta_tester"]
        self.assertEqual(
            (preset["days"], preset["slots"], preset["uses"], preset["badge"]),
            (30, 3, 1, "Beta Tester"),
        )
        self.assertEqual(preset["features"], ["stats", "diagnostics"])
        result = self.admin(
            "keys",
            count=10,
            days=preset["days"],
            slots=preset["slots"],
            uses=preset["uses"],
            valid=preset["valid"],
            features=preset["features"],
            badge=preset["badge"],
            comment="Closed beta batch",
        )
        self.assertEqual(len(result["keys"]), 10)
        self.assertEqual(len(set(result["keys"])), 10)
        self.assertEqual(result["badge"], "Beta Tester")
        self.assertTrue(result["batch"])
        with self.db.tx() as c:
            dump = "".join(c.iterdump())
            for key in result["keys"]:
                self.assertNotIn(key, dump)
        self.call("a", "activate", key=result["keys"][0])
        me = self.call("a", "me")
        self.assertIn("Beta Tester", me["badges"])
        self.assertEqual(me["license"]["slots"], 3)
        self.assertEqual(me["license"]["features"], ["diagnostics", "stats"])
        listing = self.admin("list_keys")["keys"]
        used = next(
            x
            for x in listing
            if x["batch"] == result["batch"] and x["activated"]
        )
        self.assertEqual(used["status"], "used")
        self.assertEqual(used["activated"], 1)
        self.assertEqual(used["history"][0]["account"]["username"], "a")
        self.assertEqual(
            self.admin("search", target="a")["users"][0]["uid"], "a"
        )
        overview = self.admin("overview")
        self.assertEqual(overview["counts"]["active_licenses"], 1)
        self.assertIn("Beta Tester", overview["testers"][0]["badges"])

    def test_direct_grant_uid_kkid_replace_and_revoke(self):
        with self.db.tx() as c:
            c.execute("UPDATE users SET kkid=987654321 WHERE uid='a'")
        found = self.admin("search", target="987654321")["users"][0]
        self.assertEqual(found["uid"], "a")
        self.admin_payload(
            "grant",
            uid=found["uid"],
            days=10,
            slots=1,
            features=["stats"],
            badge="Beta Tester",
            comment="Direct closed-beta grant",
            rev=0,
        )
        me = self.call("a", "me")
        self.assertEqual(me["license"]["ends"], self.now + 10 * DAY)
        self.assertIn("Beta Tester", me["badges"])
        with self.assertRaises(Error) as err:
            self.admin(
                "grant",
                target="a",
                days=30,
                slots=3,
                features=["stats", "diagnostics"],
                rev=1,
            )
        self.assertEqual(err.exception.reason, "existing_license")
        pid = self.call("a", "profiles", name="Aurora")["pid"]
        token = self.connect(pid)
        self.admin_payload(
            "grant",
            uid="a",
            days=30,
            slots=3,
            features=["stats", "diagnostics"],
            badge="Beta Tester",
            comment="Replacement",
            rev=1,
            replace=True,
        )
        self.assertEqual(self.call("a", "me")["license"]["slots"], 3)
        self.assertRaises(Error, self.call, None, "device", token=token)
        self.admin_payload("extend", uid="a", days=5, rev=2)
        self.assertEqual(
            self.call("a", "me")["license"]["ends"],
            self.now + 35 * DAY,
        )
        self.admin_payload("limit", uid="a", slots=2, rev=3)
        self.admin_payload("revoke", uid="a", rev=4)
        self.assertEqual(
            self.call("a", "me")["license"]["status"], "revoked"
        )

    def test_profile_edit_delete_and_isolation(self):
        self.grant(slots=2)
        pid = self.call("a", "profiles", name="Aurora", roblox="123")["pid"]
        self.call("a", "profiles/edit", pid=pid, name="Nova", roblox="456")
        profile = self.call("a", "me")["profiles"][0]
        self.assertEqual((profile["name"], profile["roblox"]), ("Nova", "456"))
        with self.assertRaises(Error):
            self.call("a", "profiles/edit", pid=pid, name="x", roblox="not-a-number")
        with self.assertRaises(Error):
            self.call("b", "profiles/edit", pid=pid, name="stolen")
        token = self.connect(pid)
        self.call("a", "profiles/delete", pid=pid, confirm=True)
        self.assertEqual(self.call("a", "me")["profiles"], [])
        self.assertRaises(Error, self.call, None, "device", token=token)
        self.call("a", "profiles", name="Nova")
        self.assertEqual(self.call("a", "me")["profiles"][0]["name"], "Nova")

    def test_migration_005_preserves_owner_license_data(self):
        import sqlite3
        from tempfile import TemporaryDirectory

        from kk.accounts import migrate
        from kk.storage import Store, digest

        with TemporaryDirectory() as folder:
            db = Store(Path(folder) / "upgrade.sqlite", [], clock=lambda: self.now)
            with db.tx() as c:
                c.execute(
                    "CREATE TABLE schema_versions(v INTEGER PRIMARY KEY, checksum TEXT, applied INTEGER)"
                )
                for v in (2, 3, 4):
                    body = Path(f"kk/{v:03}.sql").read_text()
                    sql = ""
                    for char in body:
                        sql += char
                        if char == ";" and sqlite3.complete_statement(sql):
                            c.execute(sql)
                            sql = ""
                    self.assertFalse(sql.strip())
                    c.execute(
                        "INSERT INTO schema_versions VALUES(?,?,?)",
                        (v, digest(body.encode()), self.now),
                    )
                c.execute(
                    "INSERT INTO users(uid,kkid,username,state,role,created) VALUES(?,?,?,'active','owner',?)",
                    ("owner", 900000000, "owner", self.now),
                )
                c.execute(
                    """INSERT INTO license_keys(id,digest,mask,days,slots,features,
                    uses,expires,revoked,comment) VALUES('k','d','KK-…-AAAA',30,3,
                    '["stats"]',1,?,0,'legacy')""",
                    (self.now + 86400,),
                )
            migrate(db)
            with db.tx() as c:
                self.assertEqual(
                    [r[0] for r in c.execute("SELECT v FROM schema_versions ORDER BY v")],
                    [2, 3, 4, 5, 6, 7],
                )
                self.assertEqual(
                    c.execute("SELECT badge FROM badges WHERE uid='owner'").fetchone()[0],
                    "Founder",
                )
                self.assertEqual(
                    c.execute(
                        "SELECT badge,batch FROM license_keys WHERE id='k'"
                    ).fetchone()[:],
                    ("", ""),
                )
                self.assertEqual(
                    c.execute("SELECT username FROM users WHERE uid='owner'").fetchone()[0],
                    "owner",
                )

    def test_native_device_projection_and_logout(self):
        self.grant(0, 3)
        pid = self.call("a", "profiles", name="primary")["pid"]
        other = self.call("a", "profiles", name="private-other")["pid"]
        with self.db.tx() as c:
            c.execute("UPDATE users SET avatar='bee3d:Baby Bee' WHERE uid='a'")
        a, b, sibling = self.connect(pid), self.connect(pid), self.connect(other)
        info = self.call(None, "device", token=a)
        self.assertEqual((info["used"], info["free"], info["term"]), (2, 1, "lifetime"))
        self.assertEqual(info["avatar_label"], "Baby Bee")
        self.assertEqual(info["profile_id"], pid)
        for hidden in (a, b, sibling, other, "private-other", "digest", "password"):
            self.assertNotIn(hidden, str(info))
        for _ in range(2):
            self.call(None, "device/logout", token=a, did="ignored")
        self.assertRaises(Error, self.call, None, "device", token=a)
        self.call(None, "device", token=b)
        self.call(None, "device", token=sibling)
        self.now += 30 * DAY
        with self.assertRaises(Error) as expired:
            self.call(None, "device", token=b)
        self.assertEqual(expired.exception.reason, "device_expired")

    def test_native_logout_while_license_lapsed(self):
        self.grant()
        pid = self.call("a", "profiles", name="temporary")["pid"]
        token = self.connect(pid)
        info = self.call(None, "device", token=token)
        self.assertEqual((info["free"], info["term"]), (0, "timed"))
        self.now += DAY + 1
        self.call(None, "device/logout", token=token)
        self.admin("extend", target="a", days=1, rev=1)
        self.assertRaises(Error, self.call, None, "device", token=token)
