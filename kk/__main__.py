import asyncio
import fcntl
import os
import time
from pathlib import Path

from aiogram import Bot
from aiohttp import web

from .api import application
from .bot import dispatcher
from .pipeline import Local, Telegram
from .protocol import require
from .storage import Grant, Store, digest


def configured_token(env):
    dedicated = env.get("KK_BOT_TOKEN")
    platform = env.get("BOT_TOKEN")
    require(not (dedicated and platform) or dedicated == platform, 422, "conflicting_bot_tokens")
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
    secret = env["KK_TEST_SECRET"]
    require(secret.startswith("s1_") and len(secret) >= 40)
    mode = runtime_mode(env)
    token = configured_token(env)
    chat = int(env["KK_TEST_CHAT"])
    require(chat > 0)
    require(
        not token
        or env.get("KK_BOT_USERNAME", "").lower().lstrip("@").startswith("kkarta"),
        403,
        "wrong_bot",
    )
    g = Grant(
        env["KK_SUBJECT"],
        env["KK_PROFILE"],
        chat,
        digest(secret.encode()),
        int(env["KK_UNTIL"]),
        channel=env["KK_BOT_USERNAME"].lower().lstrip("@") if token else "local",
    )
    require(g.owner and g.profile and g.owner != str(chat))
    require(g.until > time.time(), 403, "expired")
    path = Path(env.get("KK_DB", "data/kk.sqlite"))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Lock for the full lifetime of the only process permitted to recover jobs.
    lock = open(str(path) + ".lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    db = Store(path, [g])
    bot = Bot(token) if token else None
    transport = Telegram(bot) if bot else Local()
    polling_task = None

    def polling_ok():
        return mode == "local" or (polling_task is not None and not polling_task.done())

    app = application(db, transport, readiness=polling_ok)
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
                    dispatcher(db, transport).start_polling(
                        bot, handle_signals=False, close_bot_session=False
                    )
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
