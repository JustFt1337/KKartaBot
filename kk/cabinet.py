"""Same-origin aiohttp cabinet. Only the authenticated edge may speak for a browser."""

import asyncio
import hmac
import json
import logging
import os
import queue
import re
import smtplib
import sqlite3
import ssl
import threading
import time
from collections import deque
from email.message import EmailMessage
from pathlib import Path

from aiohttp import web

from .accounts import hashed, secret
from .protocol import Error, require

COOKIE = "__Host-kk"
PAGES = [
    "/",
    "/login",
    "/register",
    "/verify",
    "/recover",
    "/account",
    "/license",
    "/activate",
    "/profiles",
    "/devices",
    "/pair",
    "/security",
    "/stats",
    "/settings",
    "/admin",
    "/terms",
    "/privacy",
]
WEB = Path(__file__).with_name("web")
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
    "Strict-Transport-Security": "max-age=31536000",
}


class MemoryMail:
    """Bounded test mailbox. No HTTP, disk or console exposure."""

    def __init__(self):
        self.messages = deque(maxlen=50)

    def __call__(self, address, url):
        self.messages.append((address, url))


class SMTP:
    def __init__(self, env):
        self.sender, self.host, self.user, self.password = (
            env["KK_SMTP_" + k] for k in ("FROM", "HOST", "USER", "PASSWORD")
        )
        self.jobs = queue.Queue(64)
        self.failed = 0
        threading.Thread(target=self.worker, daemon=True).start()

    def __call__(self, address, url):
        try:
            self.jobs.put_nowait((address, url))
        except queue.Full:
            raise Error(503, "mail_busy") from None

    def worker(self):
        while True:
            address, url = self.jobs.get()
            try:
                msg = EmailMessage()
                msg["From"], msg["To"], msg["Subject"] = (
                    self.sender,
                    address,
                    "KARTA · KK Account",
                )
                msg.set_content(
                    "Подтвердите запрос в течение 15 минут. Если вы не отправляли запрос, проигнорируйте письмо.\nConfirm within 15 minutes. Ignore this email if you did not request it.\n\n"
                    + url
                )
                with smtplib.SMTP_SSL(
                    self.host, 465, timeout=10, context=ssl.create_default_context()
                ) as server:
                    server.login(self.user, self.password)
                    server.send_message(msg)
            except Exception as exc:
                self.failed += 1
                logging.error("KK smtp delivery failed type=%s", type(exc).__name__)
            finally:
                self.jobs.task_done()


class Limits:
    def __init__(self):
        self.windows = {}

    def check(self, key, count, span=60):
        now = time.monotonic()
        if len(self.windows) >= 10000:
            self.windows = {k: v for k, v in self.windows.items() if v[0] > now}
            require(len(self.windows) < 10000, 429, "rate")
        end, n = self.windows.get(key, (0, 0))
        if now >= end:
            end, n = now + span, 0
        require(n < count, 429, "rate")
        self.windows[key] = end, n + 1


def install(app, accounts, edge=None):
    w1 = os.getenv("KK_WEBSITE_W1") == "1"
    dist = WEB.parent / "w1"
    if w1 and not (dist / "index.html").is_file():
        raise RuntimeError("Missing WebsiteW1 build")
    from . import telemetry, releases
    from kk_classic.contract import unique

    if w1:
        releases.install(accounts.db)

        async def download(req):
            limits.check(("release", req.headers.get("X-KK-IP") if edge else req.remote), 60)
            require(not req.query_string, 404, "missing")
            require(not slots.locked(), 503, "busy")
            async with slots:
                body = await asyncio.to_thread(releases.read, accounts.db, req.match_info["key"])
            return web.Response(body=body, content_type="text/plain", charset="utf-8",
                                headers={"X-Robots-Tag": "noindex, nofollow"})

        app.router.add_get(r"/kk/releases/{key:[0-9a-f]{32}}.lua", download, allow_head=False)

    if telemetry.enabled():
        app[telemetry.DATABASE] = accounts.db
        app.cleanup_ctx.append(telemetry.maintenance)
    # FIFO before BEGIN IMMEDIATE. Cap retained bodies and keep the
    # default executor available for browser auth, S1 and diagnostics.
    live_slots = asyncio.Semaphore(48)
    live_writer = asyncio.Lock()
    pending = {}
    limits = Limits()
    slots = asyncio.Semaphore(8)

    @web.middleware
    async def protect(req, handler):
        if (
            req.path != "/health"
            and edge
            and not hmac.compare_digest(
                req.headers.get("X-KK-Edge", "").encode(), edge.encode()
            )
        ):
            return web.Response(status=404)
        try:
            res = await handler(req)
        except Error as e:
            res = web.json_response({"error": e.reason}, status=e.status)
        except sqlite3.IntegrityError:
            res = web.json_response({"error": "conflict"}, status=409)
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            OverflowError,
            RecursionError,
        ):
            res = web.json_response({"error": "invalid"}, status=422)
        except (sqlite3.Error, TimeoutError):
            res = web.json_response({"error": "busy"}, status=503)
        except web.HTTPException:
            raise
        except Exception as exc:
            # Never include untrusted payloads, headers or query strings in tracebacks.
            logging.error("KK cabinet unhandled type=%s", type(exc).__name__)
            res = web.json_response({"error": "unavailable"}, status=500)
        res.headers.update(HEADERS)
        if req.path == "/w1/lua-worker.js":
            res.headers["Content-Security-Policy"] = (
                "default-src 'none'; script-src 'wasm-unsafe-eval'; connect-src 'none'"
            )
        if res.status == 429:
            res.headers.setdefault("Retry-After", "60")
        if w1 and req.path in PAGES:
            res.headers["Content-Security-Policy"] += "; img-src 'self' data:; font-src 'self' data:"
        return res

    app.middlewares.append(protect)

    async def page(req):
        if w1 and req.path in PAGES:
            return web.Response(body=(dist / "index.html").read_bytes(), content_type="text/html", charset="utf-8")
        name = req.path[1:] if req.path in ("/style.css", "/app.js") else "index.html"
        body = (WEB / name).read_bytes()
        if name == "app.js":
            from .accounts import AVATARS
            body = body.replace(b"/*KK_AVATARS*/{}", json.dumps(AVATARS).encode())
        return web.Response(
            body=body,
            content_type={
                "index.html": "text/html",
                "style.css": "text/css",
                "app.js": "text/javascript",
            }[name],
            charset="utf-8",
        )

    async def handle(req):
        op = req.match_info.get("op", "csrf")
        live = req.path.startswith("/kk/v2/")
        require(not op.startswith("w2/"), 404, "private")
        native = live and op in telemetry.DEVICE
        if live:
            require(telemetry.enabled() and not req.query_string and (native or op in telemetry.WEB), 404, "private")
            if not native:
                op = "w2/" + op
        if op in ("profile/card", "scripts/list", "scripts/write"):
            require(w1, 404, "private")
        cookie = req.cookies.get(COOKIE, "")
        ip = req.headers.get("X-KK-IP") if edge else req.remote
        limits.check(("live" if live else "ip", ip), 180)

        def csrf(key):
            return hashed("csrf:" + key)

        remember = False
        if req.method == "GET":
            key = cookie if re.fullmatch("[A-Za-z0-9_-]{43}", cookie) else secret()
            result = {"csrf": csrf(key)}
            if key == cookie:
                key = None
        else:
            require(
                req.content_type == "application/json"
                and "Content-Encoding" not in req.headers,
                415,
                "media",
            )
            max_body = {"/kk/v1/scripts/write": releases.MAX_BODY, "/kk/v2/batches": 131072, "/kk/v2/latest": 65536}.get(req.path, 16384)
            if req.content_length is not None:
                require(0 < req.content_length <= max_body, 413, "size")
            if not native and op not in ("pair", "pair/poll", "device", "device/logout"):
                require(
                    cookie
                    and req.headers.get("Origin") == accounts.origin
                    and hmac.compare_digest(
                        req.headers.get("X-CSRF", "").encode(), csrf(cookie).encode()
                    ),
                    403,
                    "csrf",
                )
            async with asyncio.timeout(8):
                # The Worker buffers and forwards a fixed-length body, but
                # accepting bounded chunked bodies keeps the origin safe
                # behind any conforming HTTPS reverse proxy.
                buf = bytearray()
                async for chunk in req.content.iter_chunked(4096):
                    require(len(buf) + len(chunk) <= max_body, 413, "size")
                    buf.extend(chunk)
                require(buf, 413, "size")
                d = json.loads(buf, object_pairs_hook=unique) if live else json.loads(buf)
            require(type(d) == dict)
            if native:
                auth = req.headers.get("Authorization", "")
                require(len(req.headers.getall("Authorization", [])) == 1, 401, "device")
                require(re.fullmatch(r"Bearer kkd_[a-zA-Z0-9_-]{43}", auth), 401, "device")
                key = hashed(auth)
                limits.check(("w2", key), 30)
                require(not live_slots.locked() and pending.get(key, 0) < 3, 503, "busy")
                async with live_slots:
                    pending[key] = pending.get(key, 0) + 1
                    try:
                        async with asyncio.timeout(4):
                            async with live_writer:
                                result = await asyncio.to_thread(
                                    telemetry.write, accounts.db, auth[7:], op, d
                                )
                    finally:
                        pending[key] -= 1
                        if not pending[key]:
                            del pending[key]
                return web.json_response(result, status=202 if result.get("duplicate") is False else 200)
            if op in ("device", "device/logout"):
                auth = req.headers.get("Authorization", "")
                require(auth.startswith("Bearer "), 401, "device")
                d["token"] = auth[7:]
            if op == "login":
                limits.check(("login", ip, hashed(d["login"].strip().lower())), 5, 900)
                remember = d.get("remember") is True
            if op in ("recover/start", "register/start", "email/start"):
                limits.check(("mail", hashed(d["email"].strip().lower())), 3, 3600)
                limits.check(("send", ip), 20, 3600)
            if op in (
                "profile/card",
                "pair/inspect",
                "pair/decision",
                "activate",
                "pilot/import",
            ):
                limits.check((op, hashed(cookie)), 5, 300)
            if op in ("admin", "scripts/write"):
                limits.check(("admin", hashed(cookie)), 30, 300)
            if op in ("profiles", "profiles/edit", "profiles/delete", "devices/edit", "assign"):
                limits.check((op, hashed(cookie)), 30, 300)
            if op in ("pair", "telegram/login/start", "telegram/link/start"):
                limits.check((op, ip), 10)
            if op in (
                "password",
                "w2/export",
                "w2/erase",
                "email/start",
                "email/finish",
                "deletion",
                "logout-all",
                "telegram/unlink",
                "telegram/link/start",
            ):
                limits.check(("step_up", hashed(cookie)), 5, 900)
            if "password" in d:
                limits.check(("hash", ip), 20)
            require(not slots.locked(), 503, "busy")
            async with slots:
                result = await asyncio.to_thread(accounts.request, cookie, op, d)
            key = result.pop("_cookie", None)
            if key:
                result["csrf"] = csrf(key)
        res = web.json_response(result)
        if key:
            res.set_cookie(
                COOKIE,
                key,
                secure=True,
                httponly=True,
                samesite="Lax",
                path="/",
                max_age=604800 if remember else None,
            )
        return res

    if w1:
        async def bundle(req):
            name = req.match_info["file"]
            if re.fullmatch(r"art-[A-Za-z0-9_-]{16}\.js", name) and (dist / name).is_file():
                return web.Response(body=(dist / name).read_bytes(), content_type="text/javascript")
            if name not in ("lua-worker.js", "app.js", "app.css", "Appearance.jpg", "Modal.jpg", "Palette.jpg"):
                raise web.HTTPNotFound()
            mime = {"js": "text/javascript", "css": "text/css", "jpg": "image/jpeg"}[name.split(".")[-1]]
            return web.Response(body=(dist / name).read_bytes(), content_type=mime)
        app.router.add_get("/w1/{file}", bundle)
    for path in PAGES + ["/style.css", "/app.js"]:
        app.router.add_get(path, page)
    app.router.add_get("/kk/v1/csrf", handle, allow_head=False)
    app.router.add_post("/kk/v1/{op:.+}", handle)
    if telemetry.enabled():
        app.router.add_post("/kk/v2/{op}", handle)
