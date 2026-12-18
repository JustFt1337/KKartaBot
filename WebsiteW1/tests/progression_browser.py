"""Fixture-only smoke for a mounted progression panel.

Pass the URL of a locally served synthetic host and optional output directory.
This script installs no dependencies, signs in to nothing, and accepts only
localhost/127.0.0.1. Static-asset requests are allowed; live APIs are not.
"""
import asyncio, os, sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.async_api import async_playwright


async def run(url, output=None):
    origin = urlparse(url)
    if origin.scheme not in ("http", "https") or origin.hostname not in ("localhost", "127.0.0.1") or origin.username:
        raise ValueError("use a local synthetic panel fixture only")
    if output:
        output.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=os.getenv("W1_BROWSER") or None, args=["--no-sandbox"])
        try:
            for width, lang, theme in [(390, "ru", "dark"), (1440, "en", "dark")]:
                ctx = await browser.new_context(viewport={"width": width, "height": 900}, color_scheme=theme, service_workers="block")
                api_requests, errors = [], []
                async def guard(route):
                    r = route.request
                    dest = urlparse(r.url)
                    if dest.netloc != origin.netloc or dest.scheme != origin.scheme or r.method != "GET" or r.resource_type in {"fetch", "xhr", "websocket"}:
                        api_requests.append(r.url); await route.abort(); return
                    await route.continue_()
                await ctx.route("**/*", guard)
                await ctx.add_init_script("localStorage.setItem('kk-lang', '"+lang+"');")
                page = await ctx.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                await page.goto(url)
                await page.evaluate("theme=>{document.body.dataset.theme=theme}",theme)
                if await page.locator(".sg").count(): await page.locator(".sg details").first.locator("summary").first.click()
                panel = page.locator(".progression-preview")
                await panel.wait_for()
                if output: await panel.screenshot(path=output / f"progression-{width}-{lang}-{theme}-empty.png")
                def tr(ru,en): return ru if lang=="ru" else en
                await panel.get_by_role("button",name=tr("Загрузить пример","Load an example")).click()
                await panel.get_by_role("button",name=tr("Проверить план","Preview plan")).click()
                assert await panel.locator(".kp-goals li").count()==2
                tickets = await panel.locator(".kp-budget>div").first.inner_text()
                assert "11" in tickets and tr("Не хватает: 3","Shortage: 3") in tickets
                assert tr("Неизвестно","Unknown") in await panel.locator(".kp-budget>div").nth(1).inner_text()
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                if output: await panel.screenshot(path=output / f"progression-{width}-{lang}-{theme}-preview.png")
                source=panel.locator("#kp-plan")
                await source.fill("{}")
                assert not await panel.locator(".kp-goals").count()
                await panel.get_by_role("button",name=tr("Проверить план","Preview plan")).click()
                assert await panel.get_by_role("alert").count()==1
                await source.fill('[{"Type":"Bees","Data":17}]')
                await panel.locator("summary",has_text=tr("Импорт числовых","Import numeric")).click()
                await panel.get_by_role("button",name=tr("Преобразовать в ручной план","Convert to manual plan")).click()
                assert "Bee count: 17" in await panel.locator(".kp-goals").inner_text()
                assert await source.input_value()=='[{"Type":"Bees","Data":17}]'
                assert await page.evaluate("Object.keys(localStorage).length")==1
                assert not api_requests and not errors,(api_requests,errors)
                await ctx.close()
                print(f"PASS {width}px {lang} {theme}: empty, result, invalidation/error, inert import, no API or saved draft")
        finally: await browser.close()


if __name__=="__main__":
    asyncio.run(run(sys.argv[1],Path(sys.argv[2]) if len(sys.argv)>2 else None))
