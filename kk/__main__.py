import asyncio
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from aiogram import Bot
from aiohttp import web

from .api import application
from .bootstrap import pilot_config
from .bot import dispatcher
from .pipeline import Local, Telegram
from .protocol import require
from .runtime_lock import acquire_lock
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


def w25_schema(env, mode):
    """Schema 008 is used only for explicitly selected reporting modes."""
    if mode=="telegram" and env.get("KK_W2_PILOT")=="1" and env.get("KK_W26_DELIVERY")=="1":
        return env.get("KK_W25_REPORTS")=="1"
    return (
        mode == "local"
        and env.get("KK_MODE") == "local"
        and not configured_token(env)
        and env.get("KK_W2_LAB") == "1"
        and env.get("KK_W25_REPORTS") == "1"
    )


def account_runtime(env, mode):
    from .accounts import validate_public_origin

    public_origin = env.get("KK_PUBLIC_ORIGIN")
    require(mode == "local" or public_origin, 422, "public_origin_required")
    origin = validate_public_origin(public_origin or "https://kk.michaelswarm.site")
    edge = env.get("KK_EDGE_SECRET")
    require(not edge or len(edge) >= 32, 403, "edge_too_short")
    require(mode == "local" or edge, 403, "edge_required")
    require(
        edge or env.get("KK_BIND", "127.0.0.1") in ("localhost", "127.0.0.1", "::1"),
        403, "local_bind",
    )
    smtp = [bool(env.get("KK_SMTP_" + k)) for k in ("HOST", "FROM", "USER", "PASSWORD")]
    require(not any(smtp) or all(smtp), 422, "incomplete_smtp_config")
    # MemoryMail is an isolated test transport, not real registration.
    require(mode == "local" or all(smtp), 422, "smtp_required")
    return origin, edge, all(smtp)


def guard_legacy_database(path, env):
    """Do not implicitly migrate the active S1 pilot during staging."""
    if env.get("KK_ALLOW_PILOT_MIGRATION") == "1" or not path.exists():
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as c:
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "pilot" in tables and "schema_versions" not in tables:
            require(
                not c.execute("SELECT 1 FROM pilot WHERE binding<>'' LIMIT 1").fetchone(),
                403, "explicit_pilot_migration_required",
            )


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
    if env.get("KK_W2_PILOT") == "1":
        from .telemetry import pilot
        require(phase and pilot() and path.is_file() and path.stat().st_size > 0
                and env.get("KK_WEBSITE_W1") == "1" and env.get("KK_W2_LAB") != "1",
                503, "pilot_configuration")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Lock for the full lifetime of the only process permitted to recover jobs.
    try:
        lock = acquire_lock(str(path) + ".lock")
    except OSError:
        raise SystemExit("Database is already locked by another KK process") from None
    if phase:
        import json

        from .account_bot import dispatcher as account_dispatcher
        from .account_stats import AccountStats
        from .accounts import Accounts
        from .cabinet import SMTP, MemoryMail, install

        from .edge_secret import resolve_edge

        guard_legacy_database(path, env)
        resolved = resolve_edge(env, path, create=True)
        config = dict(env)
        if resolved:
            config["KK_EDGE_SECRET"] = resolved
        public_origin, edge, smtp = account_runtime(config, mode)
        mail = SMTP(env) if smtp else MemoryMail()
        if env.get("KK_W2_PILOT") == "1":
            from .pilot_check import check, verify
            # Only on first migration. Never overwrite an earlier recovery point.
            if verify(path)["schema_versions"][-1] < 7:
                check(path, path.with_name(path.name+".before-w242"))
                print("W242 backup, restore, owner and trial migration verified", flush=True)
        db = AccountStats(path, w25_lab=w25_schema(env, mode))
        if env.get("KK_W2_PILOT") == "1":
            from .pilot_check import owner_check
            with db.tx() as c:
                owner_check(c, env, db.now())
        from . import telegram_w26
        telegram_w26.install(db, local_diagnostics=(((mode == "local" and not token) or telegram_w26.telemetry.delivery_pilot()) and telegram_w26.enabled()))
        accounts = Accounts(
            db, mail,
            origin=public_origin,
            mfa=json.loads(env.get("KK_MFA", "{}")),
            bot_username=env.get("KK_BOT_USERNAME", "KKarta_app").lstrip("@"),
        )
        owner = [env.get(k) for k in (
            "KK_OWNER_KKID", "KK_OWNER_TELEGRAM", "KK_OWNER_TOTP_SEED"
        )]
        require(not any(owner) or all(owner), 422, "incomplete_owner_config")
        require(not (any(owner) and env.get("KK_INIT_OWNER_UID")), 422, "conflicting_owner_config")
        if all(owner):
            accounts.configure_owner(*owner)
        elif env.get("KK_INIT_OWNER_UID"):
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
        if bot and env.get("KK_W2_PILOT") == "1" and env.get("KK_OWNER_TELEGRAM"):
            from .farm_reports import FarmReports
            db.farm_reports = FarmReports(db, bot, path)
        install(app, accounts, edge)
        from .telegram_w2_schedule import install as install_w25

        install_w25(app, db, transport)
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
                check = None
                if getattr(db, "farm_reports", None):
                    check = asyncio.create_task(db.farm_reports.smoke())
                yield
                if check:
                    check.cancel()
                    await asyncio.gather(check, return_exceptions=True)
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
