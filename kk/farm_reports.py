"""Owner-only, private, time-limited assembly of KK farm diagnostic files."""
import asyncio
import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path

from aiogram.types import BufferedInputFile

from . import telemetry, rights
from .protocol import require

LOG = logging.getLogger(__name__)
KINDS = {"start", "interval", "disconnect", "stop", "unload", "recovered"}
COLUMNS = ["seconds", "farm", "farmPrecise", "mark", "track", "speedOverride",
           "dynamic", "speedSetting", "multiplier", "walkSpeed", "horizontal",
           "pingMs", "maxSampleGapMs", "precision", "scorch", "preciseDecisions",
           "otherDecisions", "speedChanges", "moving", "stopped", "transfer", "state",
           "peakHorizontal", "lastPreciseAgeMs", "framesPerSecond", "maxFrameMs"]
ACTIONS = ["precise", "purple", "convert", "all", "other"]


def owner(c):
    chat = os.getenv("KK_OWNER_TELEGRAM", "")
    require(telemetry.pilot() and re.fullmatch(r"[1-9]\d{0,18}", chat), 403, "owner")
    row = rights.one(c, """SELECT u.uid FROM users u JOIN identities t ON t.uid=u.uid
        WHERE u.role='owner' AND u.state='active' AND u.kkid=?
        AND t.kind='telegram' AND t.verified>0 AND t.value=?""", os.environ["KK_OWNER_KKID"], chat)
    require(row and telemetry.permitted(c, row["uid"]), 403, "owner")
    return row["uid"], int(chat)


def authorize(db, token, rev):
    with db.tx() as c:
        uid, chat = owner(c)
        dev = rights.device(c, token, db.now())
        require(uid == dev["uid"], 403, "owner")
        # Same license, device scope, pilot and consent checks as ordinary incidents.
        prefs = telemetry.ingest(c, token, "diagnostic-permissions", {"schema": 1}, db.now())
        require(prefs["diagnostics"], 403, "consent")
        require(type(rev) is int and prefs["rev"] == rev, 409, "revision")
        return chat, dev["pid"]


def validate(data):
    require(set(data) == {"kind", "run", "at", "rows", "events", "stars", "meta"})
    require(data["kind"] in KINDS and re.fullmatch("[a-f0-9]{32}", data["run"]))
    require(type(data["at"]) is int and type(data["meta"]) is dict)
    for name, width, count in (("rows", len(COLUMNS), 310), ("events", 4, 160)):
        rows = data[name]
        require(type(rows) is list and len(rows) <= count)
        for row in rows:
            require(type(row) is list and len(row) == width)
            require(all(type(v) in (float, int) and abs(v) < 1e22 for v in row))
    require(type(data["stars"]) is list and len(data["stars"]) <= 101)

    def check(v, depth):
        require(depth <= 10)
        if isinstance(v, dict):
            for key, value in v.items():
                require(re.fullmatch(r"[A-Za-z0-9_]{1,32}", key))
                require(not re.search("secret|passw|token|key|auth|cookie|webhook|email", key, re.I))
                check(value, depth+1)
        elif isinstance(v, list):
            require(len(v) <= 128)
            for value in v:
                check(value, depth+1)
        elif isinstance(v, str):
            require(re.fullmatch(r"[\w .,'/:%?!+-]{0,64}", v) and not v.startswith("kkd_"))
        else:
            require(type(v) in (int, float, bool) and abs(v) < 1e100)
    check(data["stars"], 0)
    check(data["meta"], 0)


class FarmReports:
    def __init__(self, db, bot, path):
        self.db, self.bot = db, bot
        self.receipts = Path(path).with_suffix(".farm-receipts")
        self.lock = asyncio.Lock()
        self.pending = {}
        self.sent = {}
        if self.receipts.is_file():
            self.sent = json.loads(self.receipts.read_text("ascii"))

    def remember(self, key, fingerprint):
        self.sent[key] = fingerprint
        self.sent = dict(list(self.sent.items())[-2000:])
        tmp = self.receipts.with_suffix(".farm-tmp")
        tmp.write_text(json.dumps(self.sent), "ascii")
        tmp.replace(self.receipts)

    async def send(self, chat, ident, data):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
        label = "MAIN-" if data.get("meta", {}).get("source") == "MAIN" else ""
        doc = BufferedInputFile(body, filename=f"KK-{label}{data['kind']}-{ident}.json")
        async with asyncio.timeout(18):
            caption=None
            if data["kind"] in ("disconnect","recovered"):
                with self.db.tx() as c:
                    uid,current=owner(c)
                    require(current==chat,403,"binding")
                    ru=rights.one(c,"SELECT lang FROM users WHERE uid=?",uid)[0]=="ru"
                if data["kind"]=="disconnect":
                    caption="Клиент сообщил об отключении. Причина не подтверждена." if ru else "Client reported a disconnect. Cause unconfirmed."
                else:
                    caption="Восстановлен незавершённый отчёт. Причина остановки неизвестна." if ru else "Recovered an unfinished report. Cause unknown."
            result = await self.bot.send_document(chat, doc, caption=caption, disable_notification=data["kind"] != "disconnect")
        require(result.chat.id == chat and result.message_id > 0, 503, "delivery")
        LOG.warning("KK owner report delivered: %s", data["kind"])

    async def smoke(self):
        try:
            def read():
                with self.db.tx() as c:
                    return owner(c)[1]
            chat = await asyncio.to_thread(read)
            if "smoke-v1" not in self.sent:
                await self.send(chat, "check", {"kind": "test", "at": int(time.time()),
                    "message": "KKarta · Проверка доставки файлов. Игровых данных пока нет."})
                self.remember("smoke-v1", "ok")
        except Exception as exc:
            LOG.warning("KK delivery test failed: %s", type(exc).__name__)

    async def accept(self, token, d):
        require(set(d) == {"schema", "rev", "id", "index", "count", "farm"} and d["schema"] == 2)
        ident, i, count, part = d["id"], d["index"], d["count"], d["farm"]
        require(type(ident) is str and re.fullmatch("[a-f0-9]{32}", ident))
        require(type(i) is type(count) is int and 1 <= i <= count <= 48)
        require(type(part) is str and 0 < len(part.encode()) <= 10500)
        require(not self.lock.locked(), 503, "busy")
        async with self.lock:
            chat, pid = await asyncio.to_thread(authorize, self.db, token, d["rev"])
            key = hashlib.sha256(f"{chat}:{pid}:{ident}".encode()).hexdigest()
            now = time.monotonic()
            self.pending = {k: v for k, v in self.pending.items() if now - v[0] < 360}
            require(key in self.pending or len(self.pending) < 8, 429, "rate")
            _, expected, revision, parts = self.pending.setdefault(key, (now, count, d["rev"], {}))
            require(count == expected and revision == d["rev"] and parts.get(i, part) == part, 409, "conflict")
            parts[i] = part
            if len(parts) != count:
                return {"id": ident, "received": i}
            del self.pending[key]
            raw = "".join(parts[j] for j in range(1, count+1))
            fingerprint = hashlib.sha256(raw.encode()).hexdigest()
            if key in self.sent:
                require(self.sent[key] == fingerprint, 409, "conflict")
            else:
                data = json.loads(raw)
                validate(data)
                require(data["meta"].get("source") == "MAIN", 403, "source")
                data.update(columns=COLUMNS, eventColumns=["seconds","action","walkSpeed","pingMs"],
                            actions=ACTIONS, report_id=ident, version=1)
                await self.send(chat, ident, data)
                self.remember(key, fingerprint)
            return {"id": ident, "delivered": True}
