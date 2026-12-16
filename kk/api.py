import asyncio
import sqlite3
import time

from aiohttp import web

from .pipeline import Worker
from .protocol import ALERTS, PANELS, SCENES, Error, decode, require


def application(db, transport, background=True, readiness=None):
    app = web.Application(
        client_max_size=524289, handler_args={"auto_decompress": False}
    )
    bucket = {}
    slots = asyncio.Semaphore(2)
    worker_task = None

    def allow(key, limit):
        now = int(time.monotonic() // 60)
        count, window = bucket.get(key, (0, now))
        if now != window:
            count = 0
        require(count < limit, 429, "rate")
        bucket[key] = count + 1, now

    async def handle(req):
        headers = {"Cache-Control": "no-store"}
        try:
            if req.path == "/health":
                allow(
                    ("health", req.headers.get("X-KK-IP") or req.remote),
                    120,
                )
                await asyncio.to_thread(db.health)
                require(readiness is None or readiness(), 503, "polling_unavailable")
                require(not background or (worker_task is not None and not worker_task.done()), 503, "worker_unavailable")
                return web.json_response({"status": "ok"}, headers=headers)
            allow(None, 240)
            auth = req.headers.getall("Authorization", [])
            require(
                len(auth) == 1 and auth[0].startswith("Bearer "), 401, "unauthorized"
            )
            g = await asyncio.to_thread(db.token, auth[0][7:])
            allow(g.profile, 60)
            if req.path.endswith("/preferences"):
                return web.json_response(
                    await asyncio.to_thread(db.info, g, True), headers=headers
                )
            if req.path.endswith("/registry"):
                return web.json_response(
                    dict(
                        scenes=list(SCENES),
                        visible=list(PANELS),
                        alerts=list(ALERTS),
                        registry_rev=2,
                    ),
                    headers=headers,
                )
            require(
                req.content_type == "application/json"
                and "Content-Encoding" not in req.headers,
                415,
                "media",
            )
            require(not slots.locked(), 503, "busy")
            async with slots:
                buf = bytearray()
                async with asyncio.timeout(10):
                    async for chunk in req.content.iter_chunked(16384):
                        require(len(buf) + len(chunk) <= 524288, 413, "size")
                        buf.extend(chunk)
                raw = bytes(buf)
                parsed = await asyncio.to_thread(decode, raw)
                status = await asyncio.to_thread(db.accept, g, raw, parsed)
                return web.json_response(
                    {"status": status}, status=202, headers=headers
                )
        except (sqlite3.Error, TimeoutError):
            code, reason = 503, "busy"
        except Error as e:
            code, reason = e.status, e.reason
        if code in (429, 503):
            headers["Retry-After"] = "60" if code == 429 else "3"
        return web.json_response({"error": reason}, status=code, headers=headers)

    for path in ["/health", "/kk/stats/registry", "/kk/stats/preferences"]:
        app.router.add_get(path, handle, allow_head=False)
    app.router.add_post("/kk/stats", handle)

    async def worker(app):
        nonlocal worker_task
        worker_task = asyncio.create_task(Worker(db, transport).run())
        yield
        worker_task.cancel()
        await asyncio.gather(worker_task, return_exceptions=True)

    if background:
        app.cleanup_ctx.append(worker)
    return app
