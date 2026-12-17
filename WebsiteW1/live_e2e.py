"""PYTHONPATH=. python WebsiteW1/live_e2e.py (after WebsiteW1 build).
Real loopback HTTPS + browser + SQLite; synthetic account/device only.
W1_BROWSER optionally selects Chromium, W2_SCREENSHOTS optionally saves PNGs.
"""
import asyncio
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


async def run(root):
    assert Path("kk/w1/app.js").is_file(), "Build WebsiteW1 first"
    now = NOW
    db = AccountStats(root / "test.sqlite", clock=lambda: now)
    seed(db, 1)
    accounts = Accounts(db, MemoryMail())
    with db.tx() as c:
        cookie = issue(c, "u0", "local-test", now)["_cookie"]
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
            await visit()
            await expect(section.get_by_text("No observations yet.", exact=False)).to_be_visible()
            await capture("w24-desktop-dark-empty")
            sid = w.write(db, token(0), "sessions", opening(history=False) | {"rev": 2})["sid"]
            now += 10
            huge = 10**24
            w.write(db, token(0), "batches", dict(schema=1, rev=2, sid=sid, seq=1, points=[
                dict(t=0,honey=str(huge + 1)), dict(t=10,honey=str(huge),pollen="0",capacity=None)]))
            await refresh()
            await expect(section.get_by_text("Fresh observation", exact=True)).to_be_visible()
            assert await section.locator("dd").all_text_contents() == [f"{huge:,}", "-360", "-1", "0", "—", "—"]
            await capture("w24-desktop-dark-latest")
            now += 91
            await refresh()
            await expect(section.get_by_text("Stale observation", exact=True)).to_be_visible()
            with db.tx() as c:
                c.execute("UPDATE users SET lang='ru' WHERE uid='u0'")
                c.execute("UPDATE appearance SET theme='light' WHERE uid='u0'")
            await page.set_viewport_size({"width": 390, "height":844})
            await visit()
            await expect(section.get_by_text("Устаревшее наблюдение", exact=True)).to_be_visible()
            await expect(page.locator("body")).to_have_attribute("data-theme","light")
            await capture("w24-mobile-light-stale")
            with db.tx() as c:
                assert not c.execute("SELECT 1 FROM w_point").fetchone()
                w.owner(c,"u0","consent",prefs(rev=2,stats=False,bag=False,history=False,inventory=False,diagnostics=False),now)
            await section.get_by_role("button",name="Обновить",exact=True).click()
            await expect(section.get_by_text("Передача статистики выключена для этого профиля.",exact=True)).to_be_visible()
            assert not await section.locator("dd").count()
            # A visit to Sessions must not even issue a range/list read without consent.
            await page.locator("main > .tabs button").nth(3).click()
            history = page.locator('[data-live="history"]')
            await expect(history.get_by_text("История для этого профиля выключена.", exact=False)).to_be_visible()
            assert set(live) == {"latest","preferences"}, live

            # Same synthetic profile now explicitly enables history in the isolated store.
            with db.tx() as c:
                w.owner(c,"u0","consent",prefs(rev=3,stats=True,history=True,bag=False,inventory=False,diagnostics=False),now)
            sid = w.write(db,token(0),"sessions",opening(i=2,history=True) | {"rev":4, "bag":False})["sid"]
            now += 900
            obs = [(k, None if k == 360 else str(huge + (k//30*11)%23)) for k in range(0,901,30) if k not in (600,630)]
            batches = []
            for at,value in obs:
                if not batches or at - batches[-1][0]["t"] > 120:
                    batches.append([])
                batches[-1].append(dict(t=at,honey=value))
            for n,points in enumerate(batches,1):
                w.write(db,token(0),"batches",dict(schema=1,rev=4,sid=sid,seq=n,points=points))
            await history.get_by_role("button",name="Обновить список").click()
            series = history.locator('[data-live="series"]')
            await expect(series.locator("svg")).to_be_visible()
            # [from,to) centered on the last sample: the first endpoint at t=0 is outside 15 min.
            shown = [(at,v) for at,v in obs if at>0]
            paths = await series.locator("path.honey-curve").get_attribute("d")
            assert paths.count("M") == sum(1 for (a,v),(b,wv) in zip(shown,shown[1:]) if v is not None and wv is not None and b-a<=60)
            assert await series.locator("circle.honey-point").count() == sum(v is not None for _,v in shown)
            y = await series.locator("circle.honey-point").evaluate_all("(els) => els.map(e=>e.getAttribute('cy'))")
            assert len(set(y)) > 2, "large neighbouring balances were rounded onto the same line"
            slider = series.get_by_role("slider")
            await slider.focus()
            await slider.press("Home")
            expected = await page.evaluate("(x)=>BigInt(x).toLocaleString('ru')",shown[0][1])
            await expect(series.locator("[data-selected-point]")).to_contain_text(expected)
            await slider.press("ArrowRight")
            await capture("w24-mobile-light-history")
            await history.get_by_role("button",name="24 часа").click()
            await expect(series.get_by_text("Последнее известное измерение каждого часа UTC.",exact=False)).to_be_visible()
            assert await series.locator("circle.honey-point").count() >= 1
            assert not await series.locator("path.honey-curve").count()
            with db.tx() as c:
                d = prefs(rev=4,stats=True,history=False,bag=False,inventory=False,diagnostics=False)
                w.owner(c,"u0","consent",d,now)
            count = live.count("range")
            await history.get_by_role("button",name="1 час",exact=True).click()
            await expect(history.get_by_text("История для этого профиля выключена.",exact=False)).to_be_visible()
            assert live.count("range") == count and not await history.locator("svg").count()
            await expect(history.locator("select")).to_have_count(0)
            assert not errors, errors
            await browser.close()
    finally:
        await runner.cleanup()
    print("W2.4 loopback HTTPS / Chromium: empty, exact metrics, stale, RU/EN, desktop/mobile, both themes, consent off, latest-only isolation, gated session history, raw/hour, exact chart, keyboard and gaps OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, KK_MODE="local", KK_W2_LAB="1", KK_WEBSITE_W1="1"):
        asyncio.run(run(Path(tmp)))
