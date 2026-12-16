import unittest
from unittest.mock import AsyncMock, Mock

from aiogram import Bot
from aiogram.types import Update, User

from kk.account_bot import Cabinet, dispatcher, proposal
from kk.protocol import DEFAULT, Error


class AccountBot(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.accounts = Mock(origin="https://kk.michaelswarm.site")
        self.dp = dispatcher(self.accounts, Mock())
        self.bot = Bot("123456:placeholder")
        self.bot.session = AsyncMock()
        self.sender = User(id=32, is_bot=False, first_name="Person", language_code="en")
        self.me = {
            "state": "active",
            "display": "Alex",
            "username": "test",
            "kkid": 41,
            "role": "user",
            "lang": "en",
            "tz": "UTC",
            "badges": [],
            "profiles": [],
            "devices": [],
            "sessions": [],
            "license": None,
        }

    async def feed(self, text, chat=32, kind="private"):
        msg = {"message_id": 1, "date": 1, "chat": {"id": chat, "type": kind}}
        src = {"id": 32, "is_bot": False, "first_name": "Person", "language_code": "en"}
        payload = (
            {"message": dict(msg, text=text, **{"from": src})}
            if text.startswith("/")
            else {
                "callback_query": {
                    "id": "a",
                    "from": src,
                    "message": msg,
                    "chat_instance": "a",
                    "data": text,
                }
            }
        )
        await self.dp.feed_update(
            self.bot, Update.model_validate(dict(update_id=999, **payload))
        )

    async def test_private_context(self):
        await self.feed("/start", -12, "group")
        await self.feed("a:create", 33)
        await self.feed("a:confirm:id:123456", -12, "group")
        self.accounts.bot.assert_not_called()
        self.accounts.bot.side_effect = Error(401, "unauthorized")
        await self.feed("/start")
        self.accounts.bot.assert_called_once_with("32", "me", {})
        self.assertIn("Create KK Account", str(self.bot.session.call_args))

    async def test_login(self):
        rid = "A" * 22
        self.accounts.bot.return_value = {"code": "123456", "purpose": "login"}
        await self.feed("/start " + rid)
        self.accounts.bot.assert_called_once_with("32", "inspect", {"request_id": rid})
        self.assertIn("123456", str(self.bot.session.call_args))
        await self.feed("a:confirm:" + rid + ":123456")
        self.accounts.bot.assert_called_with(
            "32", "confirm", {"request_id": rid, "code": "123456", "_update_id": 999}
        )

    async def test_bootstrap(self):
        self.accounts.bot.return_value = {"state": "bootstrap"}
        await self.feed("a:consent")
        self.accounts.bot.assert_not_called()
        await self.feed("a:create")
        self.assertEqual(
            self.accounts.bot.call_args_list[0].args,
            ("32", "create", {"consent": True, "_update_id": 999}),
        )
        self.assertIn("24 hours", str(self.bot.session.call_args))

    async def test_admin_requires_approval(self):
        ui = Cabinet(self.accounts, self.sender, 456)
        self.accounts.bot.return_value = self.me
        with self.assertRaises(Error):
            await ui.screen("admin", "block jane")
        self.accounts.bot.assert_called_once_with("32", "me", {})
        self.accounts.bot.side_effect = [
            dict(self.me, role="owner"),
            {"url": self.accounts.origin + "/admin#123"},
        ]
        self.assertIn(
            "second factor", await ui.screen("admin", "grant jane 14 2 stats")
        )
        operation = self.accounts.bot.call_args.args[-1]
        self.assertEqual(operation["features"], ["stats"])
        self.assertNotIn("confirm", operation)
        with self.assertRaises(Error):
            proposal("search jane password")

    def test_beta_keys_shortcut(self):
        command = proposal("beta_keys 10")
        self.assertEqual(command["action"], "keys")
        self.assertEqual(command["count"], 10)
        self.assertEqual(command["days"], 30)
        self.assertEqual(command["slots"], 3)
        self.assertEqual(command["uses"], 1)
        self.assertEqual(command["badge"], "Beta Tester")
        self.assertEqual(command["features"], ["stats", "diagnostics"])
        for invalid in ("beta_keys", "beta_keys 0", "beta_keys 101", "beta_keys x"):
            with self.assertRaises(Error):
                proposal(invalid)
        self.assertEqual(proposal("badge jane Early_Access").get("badge"), "Early Access")

    async def test_stats_delete_confirmation(self):
        ui = Cabinet(self.accounts, self.sender, 456)
        self.accounts.bot.side_effect = [self.me, dict(DEFAULT, upload=True, rev=2)]
        self.assertIn("delete", await ui.screen("upload:profile:2"))
        self.assertEqual(self.accounts.bot.call_count, 2)

    async def test_locales(self):
        for lang, marker in [("ru", "Мой аккаунт"), ("en", "My account")]:
            self.accounts.bot.return_value = dict(self.me, lang=lang)
            for route in (
                "home",
                "account",
                "security",
                "support",
                "devices",
                "profiles",
                "settings",
                "license",
                "stats",
            ):
                ui = Cabinet(self.accounts, self.sender, 456)
                self.assertTrue(await ui.screen(route))
                if route == "home":
                    self.assertIn(marker, str(ui.rows))
                self.assertNotIn("a:admin", str(ui.rows))

    async def test_real_bootstrap_and_dedup(self):
        import tempfile
        from pathlib import Path

        from kk.accounts import Accounts, migrate
        from kk.storage import Store

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "account.sqlite", [])
            migrate(store)
            accounts = Accounts(store, Mock())
            ui = Cabinet(accounts, self.sender, 288)
            self.assertIn("24 hours", await ui.screen("create"))
            with self.assertRaises(Error) as duplicate:
                await ui.screen("create")
            self.assertEqual(duplicate.exception.status, 409)
            account = accounts.bot("32", "me", {})
            self.assertEqual(account["state"], "bootstrap")
            self.assertEqual(account["telegram"], "32")
            self.assertEqual(
                account["kkid"], accounts.bot("32", "create", {"consent": True})["kkid"]
            )
            await Cabinet(accounts, self.sender, 289).screen("cancel")
            with self.assertRaises(Error):
                accounts.bot("32", "me", {})
