import asyncio
import fcntl
import os
from pathlib import Path

from aiogram import Bot
from aiohttp import web

from .api import application
from .bootstrap import pilot_config
from .bot import dispatcher
from .pipeline import Local, Telegram
from .protocol import require
from .storage import Grant, Store, digest


def configured_token(env):
    dedicated = env.get("KK_BOT_TOKEN")
    platform = env.get("BOT_TOKEN")
    require(
        not (dedicated and platform) or dedicated == platform,
        422,
        "conflicting_bot_tokens",
    )
    return dedicated or platform


def runtime_mode(env):
    mode = env.get("KK_MODE")
    token = configured_token(env)
    require(mode in ("local", "telegram"), 422, "explicit_mode_required")
    require(bool(token) == (mode == "telegram"), 422, "mode_token_mismatch")
    return mode


def main():
    os.umask(0o077)
    env = os.environ
    mode = runtime_mode(env)
    token = configured_token(env)
    phase = env.get("KK_ACCOUNTS") == "1"
    require(
        not token
        or env.get("KK_BOT_USERNAME", "").lower().lstrip("@").startswith("kkarta"),
        403,
        "wrong_bot",
    )
    path = Path(env.get("KK_DB", "data/kk.sqlite"))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Lock for the full lifetime of the only process permitted to recover jobs.
    lock = open(str(path) + ".lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if phase:
        import json

        from .account_bot import dispatcher as account_dispatcher
        from .account_stats import AccountStats
        from .accounts import Accounts
        from .cabinet import SMTP, MemoryMail, install

        public_origin = env.get("KK_PUBLIC_ORIGIN")
        require(mode == "local" or public_origin, 422, "public_origin_required")
        edge = env.get("KK_EDGE_SECRET")
        require(mode == "local" or (edge and len(edge) >= 32), 403, "edge_required")
        require(
            edge
            or env.get("KK_BIND", "127.0.0.1") in ("localhost", "127.0.0.1", "::1"),
            403,
            "local_bind",
        )
        mail = SMTP(env) if env.get("KK_SMTP_HOST") else MemoryMail()
        db = AccountStats(path)
        accounts = Accounts(
            db, mail,
            origin=public_origin or "https://kk.michaelswarm.site",
            mfa=json.loads(env.get("KK_MFA", "{}")),
            bot_username=env.get("KK_BOT_USERNAME", "KKarta_app").lstrip("@"),
        )
        if env.get("KK_INIT_OWNER_UID"):
            accounts.bootstrap_owner(env["KK_INIT_OWNER_UID"])
    else:
        chat = int(env["KK_TEST_CHAT"])
        require(chat > 0)
        pilot = pilot_config(env, path, mode, create=True)
        g = Grant(
            pilot["subject"],
            pilot["profile"],
            chat,
            digest(pilot["secret"].encode()),
            pilot["until"],
            channel=pilot["username"] if token else "local",
        )
        require(g.owner and g.profile and g.owner != str(chat))
        db = Store(path, [g])
    bot = Bot(token) if token else None
    transport = Telegram(bot) if bot else Local()
    polling_task = None

    def polling_ok():
        return mode == "local" or (polling_task is not None and not polling_task.done())

    app = application(db, transport, readiness=polling_ok)
    if phase:
        install(app, accounts, edge)
    if bot:

        async def poll(app):
            nonlocal polling_task
            try:
                require(
                    (await bot.get_me()).username.lower()
                    == env["KK_BOT_USERNAME"].lstrip("@").lower(),
                    403,
                    "wrong_bot",
                )
                polling_task = asyncio.create_task(
                    (
                        account_dispatcher(accounts, transport)
                        if phase
                        else dispatcher(db, transport)
                    ).start_polling(bot, handle_signals=False, close_bot_session=False)
                )
                yield
                polling_task.cancel()
                await asyncio.gather(polling_task, return_exceptions=True)
            finally:
                await bot.session.close()

        app.cleanup_ctx.insert(0, poll)
    web.run_app(
        app,
        host=env.get("KK_BIND", "127.0.0.1"),
        port=int(env.get("PORT", "8080")),
        access_log=None,
        handler_cancellation=False,
    )


if __name__ == "__main__":
    main()
