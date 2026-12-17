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
            # Damaged owner responses must not turn a string "false" or absent revision into consent.
            # Real browser transport + synthetic responses; no production traffic.
            for bad_pref in ({"stats":"false","bag":False,"rev":2},{"stats":True,"bag":False}):
                async def broken(route): await route.fulfill(status=200,json=bad_pref)
                await page.route("**/kk/v2/preferences",broken)
                before=live.count("latest")
                await visit()
                await expect(section.get_by_text("Observations could not be refreshed.",exact=False)).to_be_visible()
                assert live.count("latest")==before
                await page.unroute("**/kk/v2/preferences",broken)
            # Optional visual probes purposely hold one LOCAL response and simulate a 503.
            # Never mistake these transient-state captures for observed production failures.
            if os.getenv("W2_SCREENSHOTS"):
                await page.set_viewport_size({"width":390,"height":844})
                pending, release = asyncio.Event(), asyncio.Event()
                async def hold(route):
                    pending.set()
                    await release.wait()
                    await route.continue_()
                await page.route("**/kk/v2/latest",hold)
                try:
                    await visit()
                    await asyncio.wait_for(pending.wait(),8)
                    await expect(section.get_by_text("Loading observations…")).to_be_visible()
                    await capture("w24-mobile-dark-loading-controlled-delay")
                finally:
                    release.set()
                await expect(section.get_by_text("No observations yet.", exact=False)).to_be_visible()
                await page.unroute("**/kk/v2/latest",hold)
                with db.tx() as c:
                    c.execute("UPDATE appearance SET theme='light' WHERE uid='u0'")
                await page.set_viewport_size({"width":1280,"height":900})
                async def unavailable(route):
                    await route.fulfill(status=503,json={"error":"local_visual_fixture"})
                await page.route("**/kk/v2/latest",unavailable)
                await visit()
                await expect(section.get_by_text("Observations could not be refreshed.",exact=False)).to_be_visible()
                await expect(section.locator("dd")).to_have_count(0)
                await expect(page.locator("body")).to_have_attribute("data-theme","light")
                await capture("w24-desktop-light-error-controlled-503")
                await page.unroute("**/kk/v2/latest",unavailable)
                with db.tx() as c:
                    c.execute("UPDATE appearance SET theme='dark' WHERE uid='u0'")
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
            assert await section.locator("dd").all_text_contents() == [f"{huge:,}", "-360", "Unknown", "-1", "0", "—", "—"]
            await capture("w24-desktop-dark-latest")
            await audit_panel(page,section,(".live-label",".live-note",".live-values dt",".live-controls label"),"overview")
            group=page.get_by_role("group",name="Profile section",exact=True)
            await expect(group.get_by_role("button",pressed=True)).to_have_text("Overview")
            await group.get_by_role("button",name="Sessions").focus()
            await page.keyboard.press("Tab")
            await assert_focus(section.get_by_role("checkbox",name="Auto-refresh",exact=False))
            await page.keyboard.press("Tab")
            await assert_focus(section.get_by_role("button",name="Refresh",exact=True))
            # Real history-off response has a rate but no coverage. A controlled local
            # transport supplies zero, a full ratio and an invalid schema independently.
            ratio_box=section.locator("[data-coverage]")
            await expect(ratio_box).to_have_attribute("data-coverage","unknown")
            controlled_ratio="0"
            async def simulated_ratio(route):
                res=await route.fetch()
                payload=await res.json()
                payload["rows"][0]["session"]["coverage"]=controlled_ratio
                await route.fulfill(json=payload)
            await page.route("**/kk/v2/latest",simulated_ratio)
            for raw,state,text in [("0","zero","no covered intervals"),("1","full","whole observed span"),
                                   ("1.0001","invalid","Unknown · invalid value")]:
                controlled_ratio=raw
                await refresh()
                await expect(ratio_box).to_have_attribute("data-coverage",state)
                await expect(ratio_box).to_contain_text(text)
            await page.unroute("**/kk/v2/latest",simulated_ratio)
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
            await audit_panel(page,section,(".live-label",".live-note",".live-values dt",".live-controls label"),"overview")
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
                w.owner(c,"u0","consent",prefs(rev=3,stats=True,history=True,bag=False,inventory=True,diagnostics=False),now)
            sid = w.write(db,token(0),"sessions",opening(i=2,history=True) | {"rev":4, "bag":False})["sid"]
            now += 900
            obs = [(k, None if k == 360 else str(huge + (k//30*11)%23)) for k in range(0,901,30) if k not in (600,630)]
            batches = []
            for at,value in obs:
                if not batches or at - batches[-1][0]["t"] > 120:
                    batches.append([])
                batches[-1].append(dict(t=at,honey=value))
            for n,points in enumerate(batches,1):
                packet = dict(schema=1,rev=4,sid=sid,seq=n,points=points)
                if n == 1:
                    packet["snapshot"] = dict(kind="collections",items={"612":1})
                if n == len(batches):
                    packet["snapshot"] = dict(kind="inventory",items={"1":0,"35":12})
                w.write(db,token(0),"batches",packet)
            await page.locator("main > .tabs button").nth(0).click()
            # 900s elapsed, 90s gap plus 60s excluded around a null = 750/900 as retained by the real API.
            await expect(ratio_box).to_have_attribute("data-coverage","partial")
            await expect(ratio_box).to_contain_text("83,3")
            await capture("w24-mobile-light-partial-coverage")
            await page.locator("main > .tabs button").nth(1).click()
            notebook=page.locator('[data-live="snapshots"]')
            assert "snapshots" not in live
            await notebook.get_by_role("button",name="Показать снимки").click()
            await expect(notebook.locator("tbody tr")).to_have_count(2)
            assert await notebook.locator("tbody td").all_text_contents() == ["0","12"]
            field=notebook.get_by_role("searchbox")
            await field.fill("999")
            await expect(notebook.get_by_text("Количество неизвестно.",exact=False)).to_be_visible()
            assert not await notebook.locator("tbody tr").count()
            await field.fill("")
            await capture("w27-mobile-light-inventory")
            await audit_panel(page,notebook,(".live-label",".live-note","caption","tbody td"),"snapshot notebook")
            sections=page.get_by_role("group",name="Раздел профиля",exact=True)
            await expect(sections.get_by_role("button",pressed=True)).to_have_text("Инвентарь")
            kinds=notebook.get_by_role("group",name="Тип снимка")
            await expect(kinds.get_by_role("button",pressed=True)).to_have_text("Инвентарь")
            await kinds.get_by_role("button",name="Коллекции").focus()
            await page.keyboard.press("Tab")
            await assert_focus(field)
            await expect(field).to_have_accessible_name("Точный ID")
            count = live.count("snapshots")
            await notebook.get_by_role("button",name="Коллекции",exact=True).click()
            await expect(notebook.locator("tbody th")).to_have_text("612")
            await expect(notebook.locator("tbody td")).to_have_text("1")
            assert live.count("snapshots")==count, "switching kinds must not refetch another profile"
            await page.locator("main > .tabs button").nth(3).click()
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
            await audit_panel(page,history,(".honey-axis",".live-note","[data-selected-point]"),"session history")
            await expect(slider).to_have_accessible_name("Выбранное наблюдение")
            assert (await slider.get_attribute("aria-valuetext")).strip()
            await history.get_by_role("button",name="24 часа").click()
            await expect(series.get_by_text("Последнее известное измерение каждого часа UTC.",exact=False)).to_be_visible()
            assert await series.locator("circle.honey-point").count() >= 1
            assert not await series.locator("path.honey-curve").count()
            # Compare two *explicitly chosen* retained sessions in this profile, with no second read.
            sid_b = w.write(db,token(0),"sessions",opening(i=3,history=True) | {"rev":4, "bag":False})["sid"]
            now += 10
            w.write(db,token(0),"batches",dict(schema=1,rev=4,sid=sid_b,seq=1,
                points=[dict(t=0,honey=str(huge+40)),dict(t=10,honey=str(huge+36))]))
            await history.get_by_role("button",name="Обновить список").click()
            await expect(series.locator("svg")).to_be_visible()
            compare = history.locator('[data-live="compare"]')
            reads = len(live)
            await compare.get_by_role("button",name="Сравнить две сессии").click()
            await expect(compare.locator("dl")).to_have_count(0)
            await compare.locator("[name=comparison]").select_option(sid)
            values = await compare.locator(".compare-row dd strong").all_text_contents()
            assert values[2] == "-28" and values[5] == "+12" and values[-1] == "+890", values
            assert len(live) == reads, "comparison made unexpected API reads"
            await capture("w24-mobile-light-compare")
            await compare.get_by_role("button",name="Закрыть сравнение").click()
            now += 1
            sid_c = w.write(db,token(0),"sessions",opening(i=4,history=True) | {"rev":4, "bag":False})["sid"]
            w.write(db,token(0),"batches",dict(schema=1,rev=4,sid=sid_c,seq=1,points=[dict(t=0,honey=None)]))
            await history.get_by_role("button",name="Обновить список").click()
            await expect(series.get_by_text("В записях нет измеренного баланса мёда.")).to_be_visible()
            await compare.get_by_role("button",name="Сравнить две сессии").click()
            await compare.locator("[name=comparison]").select_option(sid)
            values = await compare.locator(".compare-row dd strong").all_text_contents()
            assert values[0] == values[2] == values[3] == values[5] == "—" and values[-3] == "0" and values[-1] == "+900", values
            with db.tx() as c:
                d = prefs(rev=4,stats=True,history=False,bag=False,inventory=False,diagnostics=False)
                w.owner(c,"u0","consent",d,now)
            count = live.count("range")
            await history.get_by_role("button",name="1 час",exact=True).click()
            await expect(history.get_by_text("История для этого профиля выключена.",exact=False)).to_be_visible()
            assert live.count("range") == count and not await history.locator("svg").count()
            await expect(history.locator("select")).to_have_count(0)
            # Exercise user-requested rights only against two disposable fixtures.
            other = w.write(db,token(1),"sessions",opening(i=1))["sid"]
            w.write(db,token(1),"batches",dict(schema=1,rev=1,sid=other,seq=1,points=[dict(t=0,honey="777")]))
            privacy = page.locator('[data-live="privacy"]')
            await privacy.get_by_role("button",name="Управление данными").click()
            await privacy.get_by_role("button",name="Экспорт в JSON").click()
            export = privacy.locator('[data-action="export"]')
            await export.locator("select[name=section]").select_option("sessions-list")
            await export.locator("input[name=password]").fill(fixture_password)
            await export.get_by_role("button",name="Подготовить страницу JSON").click()
            link = export.get_by_role("link",name="Скачать эту страницу JSON")
            await expect(link).to_be_visible()
            assert await export.locator("input[name=password]").input_value() == ""
            async with page.expect_download() as downloaded:
                await link.click()
            download = await downloaded.value
            assert download.suggested_filename == "karta-w2-p0-sessions-list-0.json"
            body = Path(await download.path()).read_text()
            b = json.loads(body)
            assert b["profile_id"] == "p0" and b["section"] == "sessions-list" and len(b["rows"]) == 3
            assert {row["sid"] for row in b["rows"]} == {sid,sid_b,sid_c} and b["next_cursor"] is None
            assert fixture_password not in body and cookie not in body and "password" not in body
            await export.locator("select[name=section]").select_option("snapshots")
            await export.locator("input[name=password]").fill(fixture_password)
            await export.get_by_role("button",name="Подготовить страницу JSON").click()
            async with page.expect_download() as downloaded:
                await link.click()
            snapshot = json.loads(Path(await (await downloaded.value).path()).read_text())
            assert snapshot["section"] == "snapshots" and {r["kind"]:r["items"] for r in snapshot["rows"]} == {"inventory":{"1":0,"35":12},"collections":{"612":1}}
            await export.locator("select[name=section]").select_option("sessions-list")
            # A deliberately malformed synthetic response must not be made downloadable.
            async def drift(route):
                await route.fulfill(json={"rev":5,"rows":[{"sid":sid,"password":"unexpected-column"}],"next_cursor":None})
            await page.route("**/kk/v2/export",drift)
            await export.locator("input[name=password]").fill(fixture_password)
            await export.get_by_role("button",name="Подготовить страницу JSON").click()
            await expect(export.get_by_role("alert")).to_be_visible()
            await expect(export.locator("a[download]")).to_have_count(0)
            await page.unroute("**/kk/v2/export",drift)
            await export.get_by_role("button",name="Отмена").click()
            await privacy.get_by_role("button",name="Подготовить удаление…").click()
            erase = privacy.locator('[data-action="erase"]')
            async def prepare():
                await erase.get_by_role("button",name="Проверить выбранный профиль").click()
                await expect(erase.locator("[name=confirmation]")).to_be_visible()
            async def fill():
                await erase.locator("[name=confirmation]").fill("УДАЛИТЬ p0")
                await erase.locator("[name=ack]").check()
                await erase.locator("[name=password]").fill(fixture_password)
            submit = erase.get_by_role("button",name="Удалить данные этого профиля")
            await prepare()
            await erase.locator("[name=confirmation]").fill("УДАЛИТЬ p1")
            await erase.locator("[name=ack]").check()
            await expect(submit).to_be_disabled()
            assert "erase" not in live
            await fill()
            # A change after preparation must cause CAS conflict, not a deletion.
            with db.tx() as c:
                w.owner(c,"u0","consent",prefs(rev=5,stats=True,history=False,bag=False,inventory=False,diagnostics=False),now)
            async with page.expect_response(lambda r:r.url.endswith("/kk/v2/erase")) as response:
                await submit.click()
            assert (await response.value).status == 409
            await expect(erase.get_by_role("alert")).to_contain_text("Настройки профиля изменились")
            with db.tx() as c:
                assert c.execute("SELECT COUNT(*) FROM w_session WHERE pid='p0'").fetchone()[0] > 0
            await prepare()
            await fill()
            async with page.expect_response(lambda r:r.url.endswith("/kk/v2/erase")) as response:
                await submit.click()
            assert (await response.value).status == 200
            await expect(privacy.get_by_role("status")).to_contain_text("удалены из текущей базы")
            with db.tx() as c:
                config = w.preferences(c,"p0")
                assert config["rev"] == 7 and all(config[k] is False for k in w.FLAGS)
                assert not c.execute("SELECT 1 FROM w_session WHERE pid='p0'").fetchone()
                assert not c.execute("SELECT 1 FROM w_latest WHERE pid='p0'").fetchone()
                assert c.execute("SELECT honey FROM w_latest WHERE pid='p1'").fetchone()[0] == "777"
                assert c.execute("SELECT 1 FROM users WHERE uid='u0'").fetchone()
            # Diagnostic retention/consent is independent from stats/history and sends no reports.
            incidents = page.locator('[data-live="incidents"]')
            await expect(incidents.get_by_role("button",name="Показать сообщения")).to_be_visible()
            assert "reports" not in live
            await incidents.get_by_role("button",name="Показать сообщения").click()
            await expect(incidents.get_by_text("Диагностика этого профиля выключена.",exact=False)).to_be_visible()
            assert "reports" not in live
            with db.tx() as c:
                w.owner(c,"u0","consent",prefs(rev=7,stats=False,history=False,bag=False,inventory=False,diagnostics=True),now)
            for i in range(28):
                now += 1
                w.write(db,token(0),"incidents",dict(schema=1,rev=8,id=f"{i:032x}",reason=("disconnect","kick","unknown")[i%3]))
            await incidents.get_by_role("button",name="Обновить сообщения").click()
            await expect(incidents.locator("li")).to_have_count(25)
            await expect(incidents.locator("li").first).to_contain_text("Отключение")
            assert await incidents.locator("time").first.get_attribute("datetime") is not None
            await incidents.get_by_role("button",name="Следующие сообщения").click()
            await expect(incidents.locator("li")).to_have_count(3)
            await expect(incidents.locator("li").first).to_contain_text("Причина не указана")
            await capture("w26-mobile-light-receipts")
            previous = live.count("reports")
            with db.tx() as c:
                w.owner(c,"u0","consent",prefs(rev=8,stats=False,history=False,bag=False,inventory=False,diagnostics=False),now)
            await incidents.get_by_role("button",name="Обновить сообщения").click()
            await expect(incidents.get_by_text("Диагностика этого профиля выключена.",exact=False)).to_be_visible()
            assert live.count("reports") == previous and not await incidents.locator("li").count()
            assert "incidents" not in live, "reading owner receipts must never send a device incident"
            # Previously retained snapshots may exist; do not request them with consent off.
            await page.locator("main > .tabs button").nth(1).click()
            previous = live.count("snapshots")
            await notebook.get_by_role("button",name="Показать снимки").click()
            await expect(notebook.get_by_text("Нет разрешения на чтение снимков.",exact=False)).to_be_visible()
            assert live.count("snapshots") == previous and not await notebook.locator("table").count()
            await check_summary(page, db, now, origin, capture)
            assert not errors, errors
            await browser.close()
    finally:
        await runner.cleanup()
    print("W2.4 loopback HTTPS / Chromium: empty, exact metrics, stale, RU/EN, desktop/mobile, both themes, consent off, latest-only isolation, gated session history, raw/hour, exact chart, keyboard/gaps, same-profile comparison without extra reads, scoped JSON export, exact confirmation, stale erase revision, profile-only erasure, independent diagnostic consent, receipt pagination, typed snapshot IDs, zero vs absent, explicit serial multi-profile reads, revision race and atomic clearing OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, KK_MODE="local", KK_W2_LAB="1", KK_WEBSITE_W1="1"):
        asyncio.run(run(Path(tmp)))
