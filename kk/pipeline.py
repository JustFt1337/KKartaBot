import asyncio
import logging

from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import BufferedInputFile

from .protocol import build


class Telegram:
    def __init__(self, bot):
        self.bot = bot

    async def send(self, chat, result):
        if not result.png:
            await self.bot.send_message(chat, result.caption)
            return None
        doc = (
            BufferedInputFile(result.png, filename="KK-Classic.png")
            if isinstance(result.png, bytes)
            else result.png
        )
        msg = await self.bot.send_document(chat, doc, caption=result.caption)
        return msg.document.file_id


    async def document(self, chat, name, mime, body, caption=None):
        if name!="KK-Disconnect.json" or mime!="application/json" or type(body) is not bytes or len(body)>1024:
            raise ValueError("invalid diagnostics")
        return await self.bot.send_document(chat,BufferedInputFile(body,filename=name),caption=caption)


class Local:
    def __init__(self):
        self.count = 0

    async def send(self, chat, result):
        self.count += 1
        return "local-" + str(self.count) if result.png else None


    async def document(self, chat, name, mime, body):
        """Local diagnostics handoff; accept only the fixed, bounded JSON document."""
        if name != "KK-Disconnect.json" or mime != "application/json" or type(body) is not bytes or len(body) > 1024:
            raise ValueError("unsupported local document")
        self.count += 1
        return "local-" + str(self.count)


class Worker:
    def __init__(self, db, transport):
        self.db = db
        self.transport = transport
        self.render = build
        self.lock = asyncio.Lock()

    async def step(self):
        async with self.lock:
            task = await asyncio.to_thread(self.db.take)
            if not task:
                return False
            j, g, p, s = task
            i = j["id"]
            try:
                result = await asyncio.to_thread(
                    self.render, j["scene"], j["end"], j["rev"], p, s
                )
            except Exception:
                await asyncio.to_thread(self.db.abort, i)
                return True
            if not await asyncio.to_thread(self.db.take, i):
                return True
            delay = 0
            file_id = None
            try:
                file_id = await asyncio.wait_for(
                    self.transport.send(g.chat, result), 40
                )
                status = "sent" if file_id or not s else "text"
            except TelegramRetryAfter as e:
                status = "failed"
                delay = max(1, e.retry_after)
            except TelegramForbiddenError:
                await asyncio.to_thread(self.db.block, g, i)
                return True
            except TelegramBadRequest:
                status = "failed"
            except Exception:
                status = "unknown"
            await asyncio.to_thread(self.db.complete, i, status, file_id, delay)
            return True

    async def run(self):
        while True:
            try:
                if not await self.step():
                    await asyncio.sleep(1)
            except Exception:
                logging.error("Statistics worker unavailable")
                await asyncio.sleep(2)
