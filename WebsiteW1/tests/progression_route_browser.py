"""Run against the LOCAL built KARTA UI only. Synthetic guest boot; no accounts."""
import asyncio, json, os, sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.async_api import async_playwright

async def run(url, evidence=None, extra_case=None):
    origin=urlparse(url)
    if origin.scheme!="http" or origin.hostname not in {"127.0.0.1","localhost"} or origin.username or origin.password or origin.path not in ("","/") or origin.fragment or origin.query:
        raise ValueError("use a local test origin only")
    if evidence: evidence.mkdir(exist_ok=True,parents=True)
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=os.getenv("W1_BROWSER") or None, args=["--no-sandbox"])
        try:
            for width,lang,theme in [(390,"ru","dark"),(1440,"en","dark")]:
                ctx=await browser.new_context(viewport={"width":width,"height":900}, service_workers="block")
                calls=[]; denied=[]; errors=[]; storage=None; failed=False
                async def guard(route):
                    req=route.request; dest=urlparse(req.url)
                    if dest.scheme==origin.scheme and dest.netloc==origin.netloc:
                        if dest.path=="/kk/v1/csrf" and req.method=="GET":
                            calls.append("csrf")
                            await route.fulfill(status=503 if failed else 200,json={"error":"unavailable"} if failed else {"csrf":"fixture-only"});return
                        if dest.path=="/kk/v1/me" and req.method=="POST":
                            calls.append("me");await route.fulfill(status=401,json={"error":"guest"});return
                        if req.method=="GET" and not dest.path.startswith("/kk/") and req.resource_type not in {"fetch","xhr","websocket"}:
                            await route.continue_();return
                    denied.append((req.method,dest.path));await route.abort()
                await ctx.route("**/*",guard)
                settings=json.dumps({"skin":"Native","theme":theme})
                await ctx.add_init_script("localStorage.setItem('kk-lang',"+json.dumps(lang)+");localStorage.setItem('kk-theme',"+json.dumps(settings)+");")
                page=await ctx.new_page();page.on("pageerror",lambda e: errors.append(str(e)))
                await page.goto(url.rstrip("/")+"/#progression")
                await page.locator(".sg details").first.locator("summary").first.click()
                panel=page.locator(".progression-preview");await panel.wait_for()
                assert await page.evaluate("document.body.dataset.theme")==theme
                assert await page.evaluate("document.documentElement.lang")==lang
                nav=page.locator("aside").locator('a[href="/#progression"]')
                assert await nav.get_attribute("class")=="active"
                assert await nav.evaluate("a=>a.previousElementSibling.getAttribute('href')")=="/#bond"
                assert await nav.evaluate("a=>a.nextElementSibling.tagName")=="SMALL"
                assert await page.locator("aside small").last.text_content()==("Профиль" if lang=="ru" else "Profile")
                if width<600:
                    await page.get_by_role("button",name="Menu").click()
                    await page.locator('dialog a[href="/#progression"]').click()
                    assert not await page.locator("dialog").count()
                def t(ru,en): return ru if lang=="ru" else en
                storage=await page.evaluate("JSON.stringify([localStorage,sessionStorage])")
                if evidence: await page.screenshot(path=evidence/f"mounted-{width}-{lang}-{theme}-empty.png")
                await ctx.set_offline(True)
                assert await page.evaluate("navigator.onLine") is False
                await panel.get_by_role("button",name=t("Загрузить пример","Load an example")).click()
                await panel.get_by_role("button",name=t("Проверить план","Preview plan")).click()
                assert await panel.locator(".kp-goals li").count()==2
                assert t("Не хватает: 3","Shortage: 3") in await panel.locator(".kp-budget>div").first.inner_text()
                assert t("Неизвестно","Unknown") in await panel.locator(".kp-budget>div").nth(1).inner_text()
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                if evidence: await page.screenshot(path=evidence/f"mounted-{width}-{lang}-{theme}-offline-preview.png",full_page=True)
                if extra_case: await extra_case(page,panel,lang,theme,width,evidence)
                assert await page.evaluate("JSON.stringify([localStorage,sessionStorage])")==storage
                assert calls==["csrf","me"] and not denied and not errors,(calls,denied,errors)
                await ctx.set_offline(False);await page.reload();await page.locator(".sg details").first.locator("summary").first.click();await panel.wait_for()
                assert not await panel.locator("#kp-plan").input_value() and not await panel.locator(".kp-goals").count()
                failed=True;await page.reload()
                await page.get_by_role("button",name=t("Повторить","Retry")).wait_for()
                assert not await panel.count()
                assert calls==["csrf","me","csrf","me","csrf"] and not denied and not errors,(calls,denied,errors)
                await ctx.close();print(f"PASS mounted /#progression: {width}px {lang} {theme}, guest nav + offline budget + no retained input + cold failure")
        finally:await browser.close()

if __name__=="__main__":asyncio.run(run(sys.argv[1],Path(sys.argv[2]) if len(sys.argv)>2 else None))
