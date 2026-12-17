"""Private, synthetic-only scenario called by live_e2e.py after its single-profile checks."""
import re
from playwright.async_api import expect
from check_dashboard_access import audit_panel
from kk import telemetry as w
from kk.rights import digest
from tests.test_telemetry import token, prefs, opening


async def check_summary(page, db, now, origin, capture):
    # Three additional profiles belong to the SAME local owner. p1 belongs to another fixture.
    with db.tx() as c:
        c.execute("UPDATE licenses SET slots=4 WHERE uid='u0'")
        for i in (2,3,4):
            pid, did, name = f"p{i}", f"d{i}", f"Fixture {i}"
            c.execute("INSERT INTO profiles(pid,uid,name,active,created,assigned) VALUES(?,'u0',?,1,?,?)",(pid,name,now,now))
            c.execute("""INSERT INTO devices(did,uid,pid,digest,name,created,expires,generation,profile_rev)
                         VALUES(?,'u0',?,?,'local fixture',?,?,1,1)""",(did,pid,digest(token(i)),now,now+86400))
            c.execute("INSERT INTO w_scope VALUES(?,1,0)",(did,))
            w.owner(c,"u0","consent",prefs(pid=pid,rev=0,stats=i!=4,history=False,bag=False,inventory=False,diagnostics=False),now)
    for i, honey in [(2,"0"),(3,str(10**24+1))]:
        sid = w.write(db,token(i),"sessions",opening(i=i,history=False)|{"rev":1,"bag":False})["sid"]
        w.write(db,token(i),"batches",dict(schema=1,rev=1,sid=sid,seq=1,points=[dict(t=0,honey=honey)]))
    await page.set_viewport_size({"width":1280,"height":900})
    await page.goto(origin+"/account")
    summary=page.locator('[data-live="manual-summary"]')
    await expect(page.get_by_role("region",name="Сводка по профилям")).to_be_visible()
    trace, active = [], set()
    high = 0
    def track(r):
        nonlocal high
        if not r.url.startswith(origin+"/kk/v2/"):
            return
        trace.append((r.url.rsplit("/",1)[1],r.post_data_json["pid"]))
        active.add(r)
        high = max(high,len(active))
    def response(r):
        active.discard(r.request)
    page.on("request",track)
    page.on("response",response)
    try:
        await summary.get_by_role("button",name="Выбрать профили").click()
        assert not await summary.locator("[value=p1]").count()
        for pid in ("p0","p2","p3"):
            await summary.locator(f"[value={pid}]").check()
        await expect(summary.locator("[value=p4]")).to_be_disabled()
        assert not trace, "opening or selecting unexpectedly sent owner reads"
        submit=summary.get_by_role("button",name="Обновить карточки")
        await submit.click()
        await expect(summary.get_by_role("status")).to_contain_text("разовое чтение")
        assert trace == [("preferences","p0"),("preferences","p2"),("latest","p2"),
                         ("preferences","p3"),("latest","p3"),("preferences","p0"),
                         ("preferences","p2"),("preferences","p3")],trace
        assert high == 1, high
        assert await page.locator('[data-summary-state="off"]').count()==1
        assert await page.locator('[data-summary-state="ready"]').count()==2
        zero=page.locator(".account").filter(has_text="Fixture 2").locator("dd").first
        await expect(zero).to_have_text("0")
        huge=page.locator(".account").filter(has_text="Fixture 3").locator("dd").first
        assert ''.join((await huge.inner_text()).split()) == str(10**24+1)
        await capture("w24-desktop-light-manual-summary")
        card=page.get_by_role("button",name="Fixture 2",exact=True)
        await expect(card).to_have_accessible_description(re.compile(r"Место назначено.*Баланс мёда.*0"))
        await audit_panel(page,card,(".summary-readout dt",".summary-readout dd",".summary-readout p"),"profile card")

        async def wrong_scope(route):
            if route.request.post_data_json["pid"]=="p3":
                await route.fulfill(json={"rev":1,"rows":[{"pid":"p2","sid":"1"*32,"at":now,"honey":"999"}],"next_cursor":None})
            else:
                await route.continue_()
        await page.route("**/kk/v2/latest",wrong_scope)
        await submit.click()
        await expect(summary.get_by_role("status")).to_contain_text("Вся сводка очищена")
        assert not await page.locator("[data-summary-state]").count()
        await page.unroute("**/kk/v2/latest",wrong_scope)

        # A revision change between the first profile and final validation discards the group.
        p2reads=0
        async def changed(route):
            nonlocal p2reads
            if route.request.post_data_json["pid"]=="p2":
                p2reads+=1
                if p2reads==2:
                    await route.fulfill(json={"rev":2,"stats":False})
                    return
            await route.continue_()
        await page.route("**/kk/v2/preferences",changed)
        await submit.click()
        await expect(summary.get_by_role("status")).to_contain_text("Разрешения изменились")
        assert not await page.locator("[data-summary-state]").count()
        await page.unroute("**/kk/v2/preferences",changed)
        await submit.click()
        await expect(summary.get_by_role("status")).to_contain_text("разовое чтение")
        count=len(trace)
        # Controlled visibility change: hiding clears everything; resuming causes no prefetch.
        await page.evaluate("""() => { Object.defineProperty(document,'visibilityState',{configurable:true,value:'hidden'});
             document.dispatchEvent(new Event('visibilitychange')); }""")
        await expect(page.locator("[data-summary-state]")).to_have_count(0)
        await page.evaluate("""() => { delete document.visibilityState; document.dispatchEvent(new Event('visibilitychange')); }""")
        await summary.locator("[value=p3]").uncheck()
        assert len(trace)==count and high==1
    finally:
        page.remove_listener("request",track)
        page.remove_listener("response",response)
