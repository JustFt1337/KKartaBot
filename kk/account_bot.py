"""Private Telegram surface. Only the account service can authorize an operation."""

import asyncio
import re
import sqlite3
import time
from datetime import UTC, datetime

from aiogram import Dispatcher, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from .protocol import Error, require

# Positional syntax deliberately excludes arbitrary payloads, OTPs, keys and credentials.
ADMIN = {
    "search": "target",
    "block": "target",
    "unblock": "target",
    "grant": "target days slots features",
    "extend": "target days rev",
    "limit": "target slots rev",
    "features": "target features rev",
    "revoke": "target rev",
    "restore": "target rev",
    "role": "target role",
    "badge": "target badge",
    "unbadge": "target badge",
    "device": "target did",
    "suspend": "target pid",
    "keys": "days slots features count uses valid",
    "beta_keys": "count",
    "list_keys": "",
    "revoke_key": "id",
    "trial": "enabled days slots features condition",
    "give_trial": "target",
    "audit": "",
    "health": "",
}


def proposal(command):
    action, *values = command.split()
    require(action in ADMIN)
    fields = ADMIN[action].split()
    require(len(fields) == len(values))
    data = {"action": action, "reason": "support"}
    for field, value in zip(fields, values):
        require(re.fullmatch(r"[a-zA-Z0-9_,.:-]{1,96}", value))
        if field in ("rev", "days", "slots", "count", "uses", "valid"):
            require(value.isdecimal() and len(value) < 10)
            value = int(value)
        elif field == "enabled":
            require(value in ("on", "off"))
            value = value == "on"
        elif field == "features":
            value = value.split(",")
        elif field in ("badge", "unbadge"):
            value = value.replace("_", " ")
        data[field] = value
    if action == "beta_keys":
        require(1 <= data["count"] <= 100, 422, "count")
        return {
            "action": "keys",
            "reason": "support",
            "days": 30,
            "slots": 3,
            "features": ["stats", "diagnostics"],
            "count": data["count"],
            "uses": 1,
            "valid": 30,
            "badge": "Beta Tester",
            "comment": "Telegram Beta Tester",
        }
    if action == "grant":
        data["rev"] = 0
    if action in ("grant", "keys"):
        data["comment"] = "Telegram"
    return data


def stamp(ts):
    return datetime.fromtimestamp(ts, UTC).strftime("%d.%m.%Y %H:%M UTC") if ts else "—"


def quiet_label(quiet, tz, translate):
    if quiet is None:
        return translate("выкл", "off") + " · " + tz
    return "–".join(f"{n // 60:02d}:{n % 60:02d}" for n in quiet) + " " + tz


def w25_status(info, translate):
    from .bot import NAMES

    t = translate
    p = info["presentation"]
    names = [t(*NAMES[k]) for k in p["visible"]]
    state_names = {
        "queued": ("в очереди", "queued"),
        "render": ("подготовка", "preparing"),
        "sending": ("передаётся локально", "handing off locally"),
        "sent": ("PNG принят стендом", "PNG accepted locally"),
        "text": ("текст принят стендом", "text accepted locally"),
        "unknown": ("результат неизвестен; без повтора", "outcome unknown; no replay"),
        "failed": ("ошибка", "failed"),
        "cancelled": ("отменено", "cancelled"),
        "expired": ("срок истёк", "expired"),
    }
    from .telemetry import delivery_pilot
    if delivery_pilot():
        state_names.update(sending=("Отправка","Sending"),sent=("PNG отправлен","PNG sent"),text=("Текст отправлен","Text sent"))
    last = info["last"]
    return "\n".join(
        [
            "KK Classic" if delivery_pilot() else "W2.5 / " + t("Локальная доставка", "Local delivery"),
            "Telegram" if delivery_pilot() else t("Только стенд: без отправки в Telegram.", "Lab only: no Telegram sends."),
            t("Язык подписи: ", "Caption language: ")
            + {"en": "English", "ru": "Русский"}[p["lang"]],
            t("Доп. панели: ", "Optional panels: ")
            + (", ".join(names) or t("нет", "none")),
            t("Тихие часы: ", "Quiet hours: ") + quiet_label(p["quiet"], p["tz"], t),
            t("Следующий запуск: ", "Next run: ") + stamp(info["next_at"]),
            t("Последнее окно расписания: ", "Latest scheduled window: ")
            + (
                stamp(last["end_at"]) + " · " + t(*state_names[last["state"]])
                if last
                else "—"
            ),
        ]
    )


class Cabinet:
    def __init__(self, accounts, sender, update_id):
        self.accounts = accounts
        self.sender = str(sender.id)
        self.update_id = update_id
        self.ru = (sender.language_code or "ru").startswith("ru")
        self.rows = []

    async def call(self, operation, **data):
        if operation not in {"me", "inspect", "stats"}:
            data["_update_id"] = self.update_id
        return await asyncio.to_thread(self.accounts.bot, self.sender, operation, data)

    def tr(self, ru, en):
        return ru if self.ru else en

    def add(self, *buttons):
        row = []
        for label, route in buttons:
            if route.startswith("/"):
                props = {"url": self.accounts.origin + route}
            else:
                props = {"callback_data": "a:" + route}
            row.append(InlineKeyboardButton(text=label, **props))
        self.rows.append(row)

    async def screen(self, route, args=""):
        t = self.tr
        key, _, arg = route.partition(":")
        if key == "inspect":
            require(re.fullmatch("[A-Za-z0-9_-]{22}", arg))
            a = await self.call("inspect", request_id=arg)
            label = (
                t("Привязать Telegram", "Link Telegram")
                if "link" in a["purpose"]
                else t("Войти", "Sign in")
            )
            self.add((label, f"confirm:{arg}:{a['code']}"))
            self.add((t("Отмена", "Cancel"), "home"))
            return f"{label} · {self.accounts.origin}\n\n{a['code']}\n\n" + t(
                "Подтвердите, только если сами начали запрос и код в вашем браузере совпадает.",
                "Confirm only if you started this request and the code matches your browser.",
            )
        if key == "confirm":
            request_id, code = arg.split(":")
            await self.call("confirm", request_id=request_id, code=code)
            return t(
                "Подтверждено. Завершите действие в исходном браузере.",
                "Confirmed. Finish in your original browser.",
            )
        if key == "consent":
            self.add((t("Условия и приватность", "Terms and privacy"), "/register"))
            self.add(
                (t("Принимаю и создаю аккаунт", "Agree and create account"), "create")
            )
            self.add((t("Назад", "Back"), "home"))
            return t(
                "Для создания KK Account примите условия и политику приватности. Аккаунт будет связан с этим Telegram.",
                "Accept the terms and privacy policy to create a KK Account linked to this Telegram.",
            )
        if key == "create":
            await self.call("create", consent=True)
        if key == "cancel":
            await self.call("cancel")
        try:
            me = await self.call("me")
        except Error as exc:
            if exc.status != 401:
                raise
            self.add((t("Создать KK Account", "Create KK Account"), "consent"))
            self.add((t("Уже есть аккаунт", "Link existing account"), "/security"))
            return "KARTA  /  KK Account\n\n" + t(
                "Для привязки войдите на сайте и откройте «Безопасность». Не отправляйте пароли или ключи в чат.",
                "To link your account, sign in on the website and open Security. Never send passwords or keys in chat.",
            )
        if me["state"] == "bootstrap":
            if key == "askcancel":
                self.add(
                    (t("Отменить регистрацию", "Cancel registration"), "cancel"),
                    (t("Назад", "Back"), "home"),
                )
                return t("Удалить незавершённый аккаунт?", "Delete unfinished account?")
            self.add((t("Завершить регистрацию", "Finish registration"), "/login"))
            self.add((t("Отменить регистрацию", "Cancel registration"), "askcancel"))
            return t(
                "В течение 24 часов войдите через Telegram на сайте, подтвердите почту и задайте пароль.",
                "Within 24 hours, sign in with Telegram on the website, verify your email and set a password.",
            )
        require(me["state"] == "active", 403)
        if key == "language":
            await self.call("language", lang=arg)
            me = await self.call("me")
            key = "home"
        self.ru = me["lang"] == "ru"
        name = f"{me['display']}  ·  KK {me['kkid']}"
        admin = me["role"] in ("moderator", "admin", "owner")
        if key == "w2d":
            from .telegram_w26 import latest, registry

            require(registry(self.accounts.db) is not None, 404, "lab_disabled")
            if not arg:
                for p in me["profiles"][:40]:
                    if p["active"]:
                        self.add((p["name"], "w2d:" + p["pid"]))
                self.add((t("Назад", "Back"), "home"))
                return t(
                    "Диагностика · выберите свой профиль.",
                    "Diagnostics · choose your profile.",
                )
            row = await asyncio.to_thread(
                latest, self.accounts.db, int(self.sender), arg
            )
            self.add((t("Профили", "Profiles"), "w2d"))
            self.add((t("Открыть кабинет", "Open dashboard"), "/account"))
            if not row:
                return t(
                    "Нет доступного отчёта, принятого после запуска сервиса.",
                    "No eligible report received since the service started.",
                )
            self.add(
                (
                    t("Получить JSON", "Get JSON"),
                    "w26:" + row["ref"],
                )
            )
            categories = {
                "disconnect": ("Отключение", "Disconnect"),
                "kick": ("Кик", "Kick"),
                "unknown": ("Причина не указана", "Reason unknown"),
            }
            return (
                t("Последнее сообщение устройства: ", "Latest device notice: ")
                + t(*categories[row["reason"]])
                + "\n"
                + t("Принято сервером: ", "Received by server: ")
                + stamp(row["received_at"])
                + "\n"
                + t(
                    "Категория указана устройством; это не подтверждённая причина или точное время отключения.",
                    "The device reported this category; it is not a verified cause or exact disconnect time.",
                )
            )
        if key in ("w2p", "w2h"):
            from .telegram_w2_schedule import settings

            pieces = arg.split(":")
            pid = pieces[0]
            options = {}
            if key == "w2h":
                require(len(pieces) == 4)
                options = dict(hours=int(pieces[1]), rev=int(pieces[2]), consent_rev=int(pieces[3]),
                               update_id=self.update_id)
            else:
                require(len(pieces) == 1)
            info = await asyncio.to_thread(settings, self.accounts.db, int(self.sender), pid, **options)
            for hours in (0, 1, 3, 6):
                label = (t("Выключить", "Off") if hours == 0 else
                         t("Интервал", "Interval") + f": {hours} " + t("ч", "h"))
                self.add((("● " if hours == info["hours"] else "○ ") + label,
                          f"w2h:{pid}:{hours}:{info['rev']}:{info['consent_rev']}"))
            self.add((t("К профилю", "Back to profile"), f"stats:{pid}"))
            self.add((t("Открыть кабинет", "Open dashboard"), "/account"))
            return w25_status(info, t)
        if key in ("home", "create"):
            self.add(
                (t("Мой аккаунт", "My account"), "account"),
                (t("Лицензия", "License"), "license"),
            )
            self.add(
                (t("Профили", "Profiles"), "profiles"),
                (t("Устройства", "Devices"), "devices"),
            )
            self.add(
                ("Statistics", "stats"),
                (t("Активировать ключ", "Activate key"), "/activate"),
            )
            self.add(
                (t("Безопасность", "Security"), "security"),
                (t("Настройки", "Settings"), "settings"),
            )
            self.add(
                (t("Веб-кабинет", "Web cabinet"), "/account"),
                (t("Поддержка", "Support"), "support"),
            )
            from .telegram_w26 import registry as w26_registry
            if (w26_registry(self.accounts.db) is not None and
                    "diagnostics" in ((me.get("license") or {}).get("features") or [])):
                self.add((t("Диагностика", "Diagnostics"), "w2d"))
            if admin:
                self.add((t("Управление", "Administration"), "admin"))
            return "KARTA    /    " + name
        if key == "account":
            self.add((t("Изменить профиль", "Edit profile"), "/account"))
            title = name + "\n@" + me["username"] + "\n" + "  ·  ".join(me["badges"])
        elif key in ("license", "trial"):
            if key == "trial":
                await self.call("trial")
                me = await self.call("me")
            lic = me.get("license")
            title = t("Лицензия отсутствует", "No license")
            if lic and lic["status"] != "none":
                end = stamp(lic["ends"]) if lic["ends"] else t("Бессрочно", "Perpetual")
                title = (
                    f"{lic['status']}  ·  {end}\n"
                    + t("Мест", "Profile slots")
                    + f"  {lic['slots']}\n"
                    + ", ".join(lic["features"])
                )
            else:
                self.add((t("Запросить пробный период", "Request trial"), "trial"))
            self.add((t("Активировать ключ", "Activate key"), "/activate"))
        elif key in ("profiles", "stats") and not arg:
            title = (
                t("Игровые профили", "Game profiles")
                if key == "profiles"
                else "Statistics  /  " + t("Тестовые данные", "Synthetic data")
            )
            if not me["profiles"]:
                title += "\n\n" + t(
                    "Добавьте первый профиль в кабинете.",
                    "Add your first profile in the cabinet.",
                )
            for p in me["profiles"][:40]:
                if p["active"]:
                    self.add((p["name"] + "  ›  Statistics", "stats:" + p["pid"]))
                else:
                    title += "\n○ " + p["name"]
            self.add((t("Управление профилями", "Manage profiles"), "/profiles"))
        elif key in ("devices", "ask", "revoke"):
            if key == "ask":
                device = next((x for x in me["devices"] if x["did"] == arg), None)
                require(device, 404)
                self.add(
                    (t("Отозвать", "Revoke"), "revoke:" + arg),
                    (t("Назад", "Back"), "devices"),
                )
                title = (
                    t("Отключить устройство ", "Disconnect device ")
                    + device["name"]
                    + "?"
                )
            else:
                if key == "revoke":
                    await self.call("revoke", did=arg)
                    me = await self.call("me")
                title = (
                    t("Устройства  /  Последняя связь", "Devices  /  Last seen")
                    if me["devices"]
                    else t("Пока нет устройств", "No devices yet")
                )
                for dev in me["devices"][:30]:
                    title += f"\n{dev['name']}  ·  {stamp(dev['seen'])}"
                    self.add(
                        (
                            t("Отключить", "Disconnect") + " · " + dev["name"],
                            "ask:" + dev["did"],
                        )
                    )
                self.add(
                    (t("Подключить устройство", "Pair device"), "/pair"),
                    (t("Все устройства", "All devices"), "/devices"),
                )
        elif key == "security":
            title = t(
                "Управляйте сеансами и паролем только на сайте КК.",
                "Manage sessions and your password only on the KK website.",
            )
            self.add((t("Пароль и сеансы", "Password and sessions"), "/security"))
        elif key == "settings":
            self.add(("English", "language:en"), ("Русский", "language:ru"))
            self.add((t("Изменить настройки", "Edit settings"), "/settings"))
            title = (
                t("Язык и часовой пояс", "Language and time zone") + "  ·  " + me["tz"]
            )
        elif key == "support":
            title = t(
                "Для входа откройте кабинет и выберите Telegram. Если вы потеряли доступ к Telegram, используйте подтверждённую почту. Для повторного подключения устройства запросите новый код на устройстве.",
                "Open the cabinet and select Telegram to sign in. If you lose Telegram access, use your verified email. To reconnect a device, request a new code on it.",
            )
            self.add(
                (t("Восстановить доступ", "Recover access"), "/recover"),
                (t("Подключить", "Pair"), "/pair"),
            )
        elif key == "admin":
            require(admin, 403)
            if args:
                result = await self.call("admin", **proposal(args))
                require(result["url"].startswith(self.accounts.origin + "/"), 403)
                self.add(
                    (
                        t("Проверить и подтвердить", "Review and confirm"),
                        result["url"][len(self.accounts.origin) :],
                    )
                )
                title = t(
                    "Проверьте параметры на сайте. Для выполнения нужны пароль и второй фактор.",
                    "Review on the website. Password and second factor required.",
                )
            else:
                title = (
                    t(
                        "Управление  /  Подготовить операцию\nПример",
                        "Administration  /  Prepare an operation\nExample",
                    )
                    + "   /admin search alex\n\n"
                )
                title += "\n".join(
                    f"/admin {a} {'10' if a == 'beta_keys' else fields}"
                    for a, fields in ADMIN.items()
                )
                title += "\n\n" + t(
                    "Укажите функции через запятую. Подтверждение и результаты доступны только на сайте.",
                    "Separate features with commas. Confirmation and results are available only on the website.",
                )
                self.add((t("Веб-панель", "Web administration"), "/admin"))
        else:
            title = await self.statistics(key, arg)
        self.add((t("‹ Главное меню", "‹ Main menu"), "home"))
        return title

    async def statistics(self, key, arg):
        from .bot import NAMES, STATUS, change
        from .protocol import ALERTS, PANELS, text

        t = self.tr
        options = (*ALERTS, *PANELS, "lang", "quiet")
        require(key in ("stats", "auto", "upload", "off", "options", *options))
        pid, _, rev = arg.partition(":")
        data = await self.call("stats", pid=pid)
        if key in ("options", *options) and (key != "stats" or rev):
            require(int(rev) == data["rev"], 409)
            if key != "options":
                new = change(data, key)
                data = await self.call(
                    "stats/configure",
                    pid=pid,
                    **{
                        field: new[field]
                        for field in (
                            "upload",
                            "auto",
                            "visible",
                            "alerts",
                            "lang",
                            "quiet",
                            "rev",
                        )
                    },
                )
            suffix = f":{pid}:{data['rev']}"
            for group, field in ((PANELS, "visible"), (ALERTS, "alerts")):
                if field == "alerts" and not data["upload"]:
                    continue
                for item in group:
                    label = ("● " if item in data[field] else "○ ") + NAMES[item][
                        not self.ru
                    ]
                    self.add((label, item + suffix))
            quiet = (
                t("Тишина", "Quiet")
                + " · "
                + quiet_label(data["quiet"], data["tz"], t)
            )
            self.add(
                (quiet, "quiet" + suffix),
                ("English" if data["lang"] == "ru" else "Русский", "lang" + suffix),
            )
            self.add((t("Назад", "Back"), "stats:" + pid))
            return t("Состав отчёта и уведомления", "Report panels and notifications")
        if key != "stats":
            require(int(rev) == data["rev"], 409)
            if key == "upload" and data["upload"]:
                self.add(
                    (t("Отключить и удалить", "Disable and erase"), "off:" + arg),
                    (t("Назад", "Back"), "stats:" + pid),
                )
                return t(
                    "Отключение загрузки удалит последний отчёт. Продолжить?",
                    "Disabling uploads will delete the latest report. Continue?",
                )
            upload = key == "upload" or (key == "auto" and data["upload"])
            auto = key == "auto" and not data["auto"]
            await self.call(
                "stats/configure", pid=pid, upload=upload, auto=auto, rev=data["rev"]
            )
            data = await self.call("stats", pid=pid)
        callback = f"{pid}:{data['rev']}"
        from .telegram_w2 import enabled as w25_enabled
        from .telemetry import delivery_pilot
        if w25_enabled() and delivery_pilot():
            for group in ((1,3,6),(12,24,48),(0,)):
                self.add(*[((str(h)+t(" ч"," h") if h else t("Сессия","Session")),f"w25:{callback}:{h}") for h in group])
            self.add((t("Расписание","Schedule"),"w2p:"+pid),
                     (t("Состав отчёта","Report panels"),"options:"+callback))
            self.add((t("Все профили","All profiles"),"stats"),(t("Разрешения","Permissions"),"/stats"))
            return "KK Classic\n"+t("Выберите период. Отчёт заканчивается на последнем измерении сессии. Изменение баланса учитывает расходы.",
                                    "Choose a period ending at the latest session sample. Balance change includes spending.")
        self.add(
            (
                t("Отключить загрузку", "Disable upload")
                if data["upload"]
                else t("Разрешить загрузку", "Allow upload"),
                "upload:" + callback,
            )
        )
        if data["upload"]:
            self.add(
                (
                    t("Остановить доставку", "Stop delivery")
                    if data["auto"]
                    else t("Доставлять в этот чат", "Deliver to this chat"),
                    "auto:" + callback,
                )
            )
        self.add(
            (t("Обновить", "Refresh"), "stats:" + pid),
            (t("Все профили", "All profiles"), "stats"),
        )
        self.add(
            (t("Настройки", "Preferences"), "options:" + callback),
            (t("Тестовый отчёт", "Test report"), "test:" + callback),
        )
        if w25_enabled():
            self.add((t("Отчёт W2 · стенд", "W2 report · local lab"), "w25:" + callback))
            self.add((t("Расписание W2 · стенд", "W2 schedule · local lab"), "w2p:" + pid))
        status = data["status"] or "—"
        title = (
            "Statistics  /  "
            + t("Тестовые данные", "Synthetic data")
            + "\n"
            + t("Связь", "Last seen")
            + "  "
            + stamp(data["last_seen"])
            + "\n"
            + t("Доставка", "Delivery")
            + "  "
            + (STATUS.get(status, status) if self.ru else status)
        )
        return (
            title
            + "\n\n"
            + (
                text(data["summary"], dict(data, lang="ru" if self.ru else "en"))
                if data["summary"]
                else t("Отчётов пока нет.", "No reports yet.")
            )
        )


def dispatcher(accounts, transport):
    dp = Dispatcher()
    demo = asyncio.Lock()
    last_demo = 0.0
    from .telegram_w2 import ManualReports

    reports = ManualReports(accounts.db, transport)
    from .telegram_w26 import Documents

    documents = Documents(accounts.db, transport)

    async def show(message, sender, update, route, args="", query=None):
        if (
            not isinstance(message, Message)
            or message.chat.type != "private"
            or message.chat.id != sender.id
        ):
            if query:
                await query.answer()
            return
        nonlocal last_demo
        ui = Cabinet(accounts, sender, update.update_id)
        try:
            if query and route.startswith("w26:"):
                await documents.send(sender.id,route[4:],update.update_id)
                await query.answer(ui.tr("JSON готов", "JSON ready"))
                return
            if query and route.startswith("w25:"):
                _, pid, rev, *period = route.split(":")
                await reports.send(sender.id, pid, int(rev), update.update_id, int(period[0]) if period else 1)
                await query.answer(ui.tr("Готово", "Ready"))
                return
            if query and route.startswith("test:"):
                from kk_classic.preview import Result, build

                _, pid, rev = route.split(":")
                require(
                    not demo.locked() and time.monotonic() - last_demo >= 10,
                    429,
                    "rate",
                )
                async with demo:
                    data = await ui.call("stats", pid=pid)
                    require(data["rev"] == int(rev), 409)
                    last_demo = time.monotonic()
                    await query.answer()
                    result = await asyncio.to_thread(build, data["lang"])
                    if data["rev"] == (await ui.call("stats", pid=pid))["rev"]:
                        try:
                            await transport.send(sender.id, result)
                        except TelegramBadRequest:
                            if data["rev"] == (await ui.call("stats", pid=pid))["rev"]:
                                await transport.send(
                                    sender.id, Result(result.caption, None)
                                )
                    return
            title = await ui.screen(route, args)
        except (Error, sqlite3.Error, ValueError, TypeError) as exc:
            detail = ui.tr(
                "Действие недоступно. Обновите /start.",
                "Action unavailable. Refresh /start.",
            )
            if isinstance(exc, Error) and exc.status == 429:
                detail = ui.tr("Повторите позже.", "Please try again later.")
            if isinstance(exc, Error) and exc.reason in ("consent","no_history"):
                detail = (ui.tr("Разрешите статистику и историю в настройках профиля.",
                                "Enable statistics and history in profile settings.")
                          if exc.reason == "consent" else
                          ui.tr("Пока нет подходящего окна наблюдений.",
                                "No eligible observation window yet."))
            if query:
                await query.answer(detail, show_alert=True)
            else:
                await message.answer(detail)
            return
        keys = InlineKeyboardMarkup(inline_keyboard=ui.rows) if ui.rows else None
        if query:
            await query.answer()
            try:
                await message.edit_text(
                    title[:4096], reply_markup=keys, parse_mode=None
                )
            except TelegramBadRequest as exc:
                if "message is not modified" not in exc.message:
                    raise
        else:
            await message.answer(title[:4096], reply_markup=keys, parse_mode=None)

    @dp.message(Command("start", "admin"), F.chat.type == "private")
    async def start(message, command, event_update):
        arg = (command.args or "").strip()
        route = (
            "admin"
            if command.command == "admin"
            else ("inspect:" + arg if arg else "home")
        )
        await show(message, message.from_user, event_update, route, arg)

    @dp.callback_query(F.data.startswith("a:"))
    async def action(query, event_update):
        await show(
            query.message, query.from_user, event_update, query.data[2:], query=query
        )

    return dp
