import asyncio
import time

from aiogram import Dispatcher, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from kk_classic.preview import Result, build

from .protocol import ALERTS, PANELS, Error, text

NAMES = {
    "bag": ("Рюкзак", "Backpack"),
    "buffs": ("Баффы", "Buff uptime"),
    "effects": ("Эффекты", "Effects"),
    "planters": ("Плантеры", "Planters"),
    "stats": ("Счётчики", "Counters"),
    "session": ("Сессия", "Session"),
    "bag_full": ("Рюкзак полон", "Bag full"),
    "planter_ready": ("Плантер готов", "Planter ready"),
    "upload": ("Приём данных", "Allow upload"),
    "auto": ("Автоотправка", "Auto delivery"),
}
STATUS = {
    "sent": "доставлен",
    "queued": "в очереди",
    "sending": "отправляется",
    "text": "отправлен текст",
    "suppressed": "подавлен",
    "unknown": "исход неизвестен",
    "cancelled": "отменён",
    "expired": "истёк",
    "failed": "ошибка",
}


def menu(info, latest, page="home"):
    p = info["settings"]
    rev = info["rev"]
    en = p["lang"] == "en"

    def tr(a, b):
        return b if en else a

    rows = []

    def add(*items):
        rows.append(
            [
                InlineKeyboardButton(text=name, callback_data=f"kk:{action}:{rev}")
                for action, name in items
            ]
        )

    def toggle(key, value):
        return key, ("🟢 " if value else "⚪ ") + NAMES[key][en]

    title = "🍯  Konturnaya Karta"
    if page == "settings":
        title += tr("  /  Настройки", "  /  Settings") + f"  ·  v{rev}"
        add(toggle("upload", p["upload"]), toggle("auto", p["auto"]))
        for k in ALERTS:
            add(toggle(k, k in p["alerts"]))
        add(
            (
                "quiet",
                tr("🌙 Тишина", "🌙 Quiet")
                + " · "
                + ("22–08 UTC" if p["quiet"] else tr("выкл", "off")),
            )
        )
        add(
            ("panels", tr("📐 Состав отчёта", "📐 Report panels")),
            ("lang", "Русский" if en else "English"),
        )
    elif page == "panels":
        title += tr("  /  Состав отчёта", "  /  Report panels")
        for k in PANELS:
            add(toggle(k, k in p["visible"]))
    else:
        state = latest["status"] if latest else "—"
        seen = info["last_seen"]
        title += tr(
            "\nСтатистика  ·  Синтетический профиль",
            "\nStatistics  ·  Synthetic profile",
        )
        title += (
            "\n\n"
            + tr("Устройство  ", "Device  ")
            + (
                tr("разрешено", "enabled")
                if info["enabled"]
                else tr("отозвано", "revoked")
            )
        )
        title += (
            "\n"
            + tr("Последняя связь  ", "Last contact  ")
            + (time.strftime("%d.%m %H:%M UTC", time.gmtime(seen)) if seen else "—")
        )
        title += (
            "\n"
            + tr("Доставка  ", "Delivery  ")
            + (state if en else STATUS.get(state, state))
        )
        if latest:
            add(("latest", tr("📊 Последний отчёт", "📊 Latest report")))
        add(("test", tr("🧪 Тестовый отчёт", "🧪 Test report")))
        add(("settings", tr("⚙ Настройки", "⚙ Settings")))
    if page != "home":
        add(("settings" if page == "panels" else "home", tr("‹ Назад", "‹ Back")))
    return title, InlineKeyboardMarkup(inline_keyboard=rows)


def change(p, key):
    p = p.copy()
    if key in ("auto", "upload"):
        p[key] = not p[key]
    elif key == "lang":
        p[key] = "en" if p["lang"] == "ru" else "ru"
    elif key == "quiet":
        p[key] = None if p["quiet"] else [1320, 480]
    elif key in PANELS or key in ALERTS:
        field = "alerts" if key in ALERTS else "visible"
        p[field] = sorted(set(p[field]) ^ {key})
    else:
        raise Error(422, "action")
    return p


def dispatcher(db, transport):
    dp = Dispatcher()
    chats = {g.chat: g for g in db.grants.values()}
    last = {}
    demo = asyncio.Lock()

    async def screen(g, page):
        return menu(
            await asyncio.to_thread(db.info, g),
            await asyncio.to_thread(db.latest, g),
            page,
        )

    @dp.message(CommandStart(), F.chat.type == "private")
    async def start(m):
        g = chats.get(m.chat.id)
        if not g:
            return
        try:
            title, keys = await screen(g, "home")
        except Error:
            return
        await m.answer(title, reply_markup=keys)

    @dp.callback_query(F.data.startswith("kk:"))
    async def action(q):
        g = chats.get(q.from_user.id)
        if not g or not q.message or q.message.chat.id != g.chat:
            return await q.answer()
        en = False
        try:
            _, key, rev = q.data.split(":")
            info = await asyncio.to_thread(db.info, g)
            p = info["settings"]
            en = p["lang"] == "en"
            if int(rev) != info["rev"]:
                await q.answer("Updated" if en else "Настройки обновлены")
                key = "home"
            elif key in ("test", "latest"):
                now = time.monotonic()
                if demo.locked() or now - last.get(g.profile, -100) < 10:
                    return await q.answer("Please wait" if en else "Подождите")
                last[g.profile] = now
                await q.answer()
                async with demo:
                    if key == "test":
                        result = await asyncio.to_thread(build, p["lang"])
                    else:
                        latest = await asyncio.to_thread(db.latest, g)
                        if not latest:
                            return
                        state = latest["status"]
                        result = Result(
                            text(latest["summary"], p)
                            + "\n"
                            + (state if en else STATUS.get(state, state)),
                            latest["file_id"],
                        )
                    if (await asyncio.to_thread(db.info, g))["rev"] != int(rev):
                        return
                    if key == "latest" and latest != await asyncio.to_thread(
                        db.latest, g
                    ):
                        return
                    try:
                        await transport.send(g.chat, result)
                    except TelegramBadRequest:
                        if (
                            result.png
                            and (await asyncio.to_thread(db.info, g))["rev"] == int(rev)
                            and (
                                key == "test"
                                or latest == await asyncio.to_thread(db.latest, g)
                            )
                        ):
                            await transport.send(g.chat, Result(result.caption, None))
                return
            else:
                if key not in ("settings", "panels", "home"):
                    await asyncio.to_thread(db.update, g, int(rev), change(p, key))
                    key = "panels" if key in PANELS else "settings"
                await q.answer()
            title, keys = await screen(g, key)
            await q.message.edit_text(title, reply_markup=keys)
        except (Error, ValueError):
            await q.answer("Refresh /start" if en else "Обновите /start")

    return dp
