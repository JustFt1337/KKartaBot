"""PYTHONPATH=. python WebsiteW1/native_e2e.py (after WebsiteW1 build).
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
from tests.test_overview import specimen, batch, full
async def run(root):
    assert Path("kk/w1/app.js").is_file(), "Build WebsiteW1 first"
    now = NOW
    db = AccountStats(root / "test.sqlite", clock=lambda: now)
    seed(db, 4)
    w.write(db, token(1), "permissions", {"schema": 1})  # initial device handshake before advancing the fixture clock
    accounts = Accounts(db, MemoryMail())
    with db.tx() as c:
        cookie = issue(c, "u0", "local-test", now)["_cookie"]
        fixture_password = "synthetic-W2-browser-fixture"
        c.execute("INSERT INTO credentials VALUES(?,?)", ("u0", accounts.ph.hash(fixture_password)))
        for i in (2,3):
            c.execute("DELETE FROM w_consent WHERE pid=?",(f"p{i}",))
            c.execute("DELETE FROM devices WHERE pid=?",(f"p{i}",))
            c.execute("UPDATE profiles SET uid='u0' WHERE pid=?",(f"p{i}",))
            from kk.rights import digest
            c.execute("INSERT INTO devices SELECT ?,uid,?,?,name,created,seen,expires,generation,profile_rev FROM devices WHERE did='d0'",
                      (f"d{i}",f"p{i}",digest(token(i))))
            c.execute("INSERT INTO w_scope VALUES(?,1,1)",(f"d{i}",))
            w.owner(c,"u0","consent",prefs(f"p{i}"),now)
        c.execute("UPDATE users SET lang='ru',display='Lab reviewer' WHERE uid='u0'")
        c.execute("UPDATE profiles SET name='Moonberry' WHERE pid='p0'")
        c.execute("INSERT INTO appearance VALUES('u0','Native','dark','auto',0,0,0,0)")
        c.execute("UPDATE profiles SET name='PandaMint' WHERE pid='p2'")
        c.execute("UPDATE profiles SET name='NightCub' WHERE pid='p3'")
    sid=w.write(db,token(0),"sessions",opening())["sid"]
    for i in (2,3):
        other=w.write(db,token(i),"sessions",opening(i))["sid"]
        w.write(db,token(i),"batches",batch(other,1,(0,"0" if i==2 else "2240000000000")))
        if i==3:
            w.write(db,token(i),"end",dict(schema=1,rev=1,sid=other))
    now+=60
    payload=batch(sid,1,*[(i,str(19620000000000+i*2024674)) for i in range(0,61,5)])
    payload["points"][-1].update(pollen="346500000",capacity="525000000")
    native=specimen()
    for i,offer in enumerate(native["gear"]["shop"]):
        offer.update(eligible=i<5,nextUpdate=now+8000)
    w.write(db,token(0),"batches",dict(payload,native=native))
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=127.0.0.1", "-keyout", "key", "-out", "cert"],
                   cwd=root, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tls.load_cert_chain(root / "cert", root / "key")
    if os.getenv("W242_TEST_PILOT"):
        with db.tx() as c:
            c.execute("UPDATE users SET username='JustFt',role='owner' WHERE uid='u0'")
            c.execute("UPDATE licenses SET ends=NULL,slots=100 WHERE uid='u0'")
        os.environ.update(KK_MODE="telegram",KK_W2_LAB="0",KK_W2_PILOT="1",
                          KK_W2_OWNER_UID="u0",KK_W2_PROFILES="p0,p2,p3")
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
            page.set_default_timeout(6000)
            if os.getenv("W242_TEST_PILOT"):
                guest = await browser.new_page(ignore_https_errors=True)
                await guest.goto(origin + "/")
                await guest.locator(".hero").wait_for()
                await guest.locator(".studio-window").first.wait_for(state="attached")
                await guest.close()
                await page.goto(origin + "/")
                await page.locator(".hero").wait_for()
                await page.goto(origin + "/#builder")
                await page.locator('main a[href="/#tools"]').wait_for()
                assert not await page.locator(".comb, .studio-window").count()
            await page.goto(origin+"/account")
            await page.locator(".account").first.wait_for()
            for tool in ("rank", "builder", "recipe", "bond", "progression"):
                assert await page.locator(f'aside a[href="/#{tool}"]').count() == 1
            await page.wait_for_load_state("networkidle")
            async def shots(name):
                for width in (390,768,1280,1440,1920):
                    await page.set_viewport_size(dict(width=width,height=950))
                    await page.evaluate("document.fonts.ready")
                    await page.wait_for_timeout(120)
                    if folder:=os.getenv("W2_SCREENSHOTS"):
                        dst=Path(folder)
                        dst.mkdir(parents=True,exist_ok=True)
                        await page.screenshot(path=dst/f"{name}-{width}.png",full_page=True)
                    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), (name,width)
            await shots("accounts")
            await page.locator("#account-name-p0").click()
            await page.locator(".ov .stock").wait_for()
            assert await page.locator(".ov .dial").count()==5
            assert await page.locator(".medals button").count()==7
            await shots("overview")
            await page.locator(".medals button").first.click()
            await page.locator(".ov-logs summary").click()
            await page.locator(".ov .action button").click()
            await page.get_by_text("Нет новых данных",exact=True).wait_for()
            assert await page.locator(".ov-logs").evaluate("el=>el.open")
            now+=5
            w.write(db,token(0),"batches",dict(batch(sid,2,(65,"19620121480440")),native={"stock":{"Ticket":2,"Oil":0}}))
            await page.locator(".ov .action button").click()
            await page.locator(".stock .gain").wait_for()
            assert await page.locator(".stock .lost").inner_text()=="-30"
            now+=5
            large=full()
            large["stock"].pop("0"*48)
            large["stock"]["Ticket"]="9"*30
            w.write(db,token(0),"batches",dict(batch(sid,3,(70,"9"*30)),native=large))
            await page.locator(".ov .action button").click()
            await page.locator(".stock .exact").nth(511).wait_for(state="attached")
            assert "".join(filter(str.isdigit,await page.locator(".stock .gain").get_attribute("title")))==str(10**30-3)
            for width in (390,768,1280,1440,1920):
                await page.set_viewport_size(dict(width=width,height=950))
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),width
            await page.reload()
            await page.locator(".ov .stock").wait_for()
            for pid,name in (("p2","partial"),("p3","ended")):
                await page.locator(".ov .back").click()
                await page.locator("#account-name-"+pid).click()
                await page.wait_for_load_state("networkidle")
                assert not await page.locator(".ov .stock").count()
                await shots(name)
            with db.tx() as c:
                c.execute("UPDATE licenses SET status='revoked' WHERE uid='u0'")
            await page.locator(".ov .action button").click()
            await page.get_by_text("Нет доступа",exact=True).wait_for()
            assert not await page.locator(".metrics .exact").count()
            assert not errors,errors
            await browser.close()
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, KK_MODE="local", KK_W2_LAB="1", KK_WEBSITE_W1="1"):
        asyncio.run(run(Path(tmp)))
