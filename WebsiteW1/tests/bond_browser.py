"""Real Chromium, local production bundle; synthetic guest bootstrap, never network.
Usage: python WebsiteW1/tests/bond_browser.py [directory-for-screenshots]
Build W1 first. Set W1_BROWSER for a system Chromium path.
"""
from pathlib import Path
import asyncio
import os
import sys
from urllib.parse import urlparse
from playwright.async_api import async_playwright

DIST = Path(__file__).resolve().parents[2] / "kk" / "w1"
ORIGIN = "https://w3-bond.invalid"

async def run(output=None):
    if output: output.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=os.getenv("W1_BROWSER"), args=["--no-sandbox"])
        try:
            for width, lang, theme in [(390, "ru", "dark"), (1440, "en", "light")]:
                ctx = await browser.new_context(viewport={"width": width, "height": 900}, color_scheme=theme, service_workers="block")
                errors, unexpected, apis = [], [], []
                async def local(route):
                    req = route.request
                    u = urlparse(req.url)
                    if u.scheme != "https" or u.netloc != "w3-bond.invalid":
                        unexpected.append(req.url); await route.abort(); return
                    if u.path in ("/", "/w1/app.js", "/w1/app.css") and req.method == "GET":
                        f = {"/":"index.html", "/w1/app.js":"app.js", "/w1/app.css":"app.css"}[u.path]
                        await route.fulfill(path=DIST / f); return
                    if (u.path, req.method) in [("/kk/v1/csrf", "GET"), ("/kk/v1/me", "POST")]:
                        apis.append(u.path)
                        await route.fulfill(status=200 if u.path.endswith("csrf") else 401,
                            json={"csrf":"synthetic"} if u.path.endswith("csrf") else {"error":"guest"}); return
                    unexpected.append(req.url); await route.abort()
                await ctx.route("**/*", local)
                await ctx.add_init_script("localStorage.setItem('kk-lang', '"+lang+"'); localStorage.setItem('kk-theme', JSON.stringify({skin:'Native',theme:'"+theme+"',motion:true,hives:true,statistics:true,collections:true,numbers:'auto'}))")
                page = await ctx.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                await page.goto(ORIGIN + "/#bond")
                await page.locator("fieldset input").first.wait_for()
                assert await page.evaluate("document.documentElement.lang") == lang
                assert await page.evaluate("document.body.dataset.theme") == theme
                fields = page.locator("fieldset input")
                # 2 bees at level 2, each 35/40 toward level 3: 2 treats in total.
                for i, value in enumerate(["2", "3", "2", "35"]): await fields.nth(i).fill(value)
                summary = page.locator("section[aria-live]")
                assert await summary.locator("strong").all_text_contents() == ["10","2","2"]
                await page.get_by_label("Treat inventory" if lang=="en" else "Лакомства в запасе").fill("1")
                assert await summary.locator("strong").all_text_contents() == ["10","2","1"]
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), "horizontal overflow"
                if output: await page.screenshot(path=output / f"bond-{width}-{lang}-{theme}.png", full_page=True)
                await fields.nth(3).fill("40")  # Erroneous threshold: no old result remains.
                assert await summary.locator("strong").count() == 0
                assert ("threshold" if lang=="en" else "Укажите") in await summary.inner_text()
                await page.get_by_role("button", name="Use builder" if lang=="en" else "Из Hive Builder").click()
                assert await page.locator("fieldset").count() > 0
                for fieldset in await page.locator("fieldset").all():
                    assert await fieldset.locator("input").nth(3).input_value()=="0"
                assert not errors, errors
                assert not unexpected, unexpected
                assert apis == ["/kk/v1/csrf", "/kk/v1/me"], apis
                await ctx.close()
                print(f"PASS {width}px {lang} {theme}: guest route, exact totals, invalid state, builder, layout, no outbound calls")
        finally: await browser.close()

if __name__ == "__main__":
    asyncio.run(run(Path(sys.argv[1]) if len(sys.argv)>1 else None))
