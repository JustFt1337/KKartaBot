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
        self.admin("restore", target="a", rev=3)
        self.assertRaises(Error, self.call, None, "device", token=y)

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
