"""PYTHONPATH=. python WebsiteW1/live_e2e.py (after WebsiteW1 build).
Real loopback HTTPS + browser + SQLite; synthetic account/device only.
W1_BROWSER optionally selects Chromium, W2_SCREENSHOTS optionally saves PNGs.
"""
import asyncio
import json
import os
import ssl
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch
from aiohttp import web
from playwright.async_api import async_playwright, expect
from kk.accounts import Accounts, issue
from kk.api import application
from kk.cabinet import MemoryMail, install
from kk.pipeline import Local
from kk import telemetry as w
from tests.test_telemetry import AccountStats, NOW, opening, prefs, seed, token
from check_dashboard_access import audit_panel, assert_focus
from check_manual_summary import check_summary


async def run(root):
    assert Path("kk/w1/app.js").is_file(), "Build WebsiteW1 first"
    now = NOW
    db = AccountStats(root / "test.sqlite", clock=lambda: now)
    seed(db, 2)
    w.write(db, token(1), "permissions", {"schema": 1})  # initial device handshake before advancing the fixture clock
    accounts = Accounts(db, MemoryMail())
    with db.tx() as c:
        cookie = issue(c, "u0", "local-test", now)["_cookie"]
        fixture_password = "synthetic-W2-browser-fixture"
        c.execute("INSERT INTO credentials VALUES(?,?)", ("u0", accounts.ph.hash(fixture_password)))
        w.owner(c, "u0", "consent", prefs(rev=1, history=False, inventory=False, diagnostics=False), now)
        c.execute("UPDATE users SET lang='en',display='Lab reviewer' WHERE uid='u0'")
        c.execute("UPDATE profiles SET name='W2 fixture' WHERE pid='p0'")
        c.execute("INSERT INTO appearance VALUES('u0','Native','dark','auto',0,0,0,0)")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=127.0.0.1", "-keyout", "key", "-out", "cert"],
                   cwd=root, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tls.load_cert_chain(root / "cert", root / "key")
    app = application(db, Local(), False)
    install(app, accounts)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0, ssl_context=tls).start()
        origin = f"https://127.0.0.1:{runner.addresses[0][1]}"
        accounts.origin = origin
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(executable_path=os.getenv("W1_BROWSER"), args=["--no-sandbox"])
            context = await browser.new_context(ignore_https_errors=True, viewport={"width": 1280, "height": 900})
            await context.add_cookies([{"name":"__Host-kk","value":cookie,"url":origin, "secure":True,
                                         "httpOnly":True,"sameSite":"Strict"}])
            page = await context.new_page()
            errors, live = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: live.append(r.url.split("/kk/v2/")[1]) if "/kk/v2/" in r.url else None)
            # Do not fetch any external or review-only assets, even on an attached network.
            await context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort())
            section = page.locator('[data-live="overview"]')
            async def visit():
                await page.goto(origin + "/account")
                await page.locator(".account").first.click()
                await expect(section).to_be_visible()
            async def capture(name):
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), name
                if folder := os.getenv("W2_SCREENSHOTS"):
                    dst = Path(folder)
                    dst.mkdir(parents=True, exist_ok=True)
                    await page.screenshot(path=dst / (name + ".png"), full_page=True)
            async def refresh():
                async with page.expect_response(lambda r: r.url.endswith("/kk/v2/latest")):
                    await section.get_by_role("button", name="Refresh", exact=True).click()
            with db.tx() as c:
                w.owner(c,"u0","consent",prefs(rev=2,stats=True,history=True,bag=True,inventory=False,diagnostics=False),now)
            sid=w.write(db,token(0),"sessions",opening(history=True)|{"rev":3})["sid"]
            for i in range(16):
                if i: now += 60
                point=dict(t=i*60,honey=str(840000+i*4400 + (i%4)*2300)) if i<15 else dict(t=900,honey="910250",pollen="1400",capacity="4000")
                w.write(db,token(0),"batches",dict(schema=1,rev=3,sid=sid,seq=i+1,points=[point]))
            await visit()
            await expect(section.get_by_text("910,250",exact=True)).to_be_visible()
            history=page.locator('[data-live="history"]')
            await expect(history.locator("svg")).to_be_visible()
            await history.get_by_role("button",name="1 hour",exact=True).click()
            await expect(history.locator("svg")).to_be_visible()
            await section.locator("summary").click()
            await expect(section.locator("#coverage-note")).to_be_visible()
            await section.locator("summary").click()
            await history.get_by_role("button",name="15 min",exact=True).click()
            await expect(history.locator("svg")).to_be_visible()
            assert not await page.get_by_role("button",name="Sessions",exact=True).count()
            assert not any("reports"==x for x in live)
            for width in [390,768,1280,1440]:
                await page.set_viewport_size({"width":width,"height":900})
                await capture("dashboard-"+str(width))
            assert not errors,errors
            await browser.close()
    finally:
        await runner.cleanup()
    print("Dashboard: real HTTPS, balance, period change, Coverage disclosure and four dark viewport checks passed")

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, KK_MODE="local", KK_W2_LAB="1", KK_WEBSITE_W1="1"):
        asyncio.run(run(Path(tmp)))
