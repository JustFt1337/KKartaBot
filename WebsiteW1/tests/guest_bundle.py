"""Isolated guest bootstrap with a real Chromium and locally built W1 bundle."""
from pathlib import Path
import asyncio
import os
from urllib.parse import urlparse
from playwright.async_api import async_playwright

DIST = Path(__file__).resolve().parents[2] / "kk" / "w1"
ORIGIN = "https://w3-guest.invalid"

async def run_guest(route_name, check, output=None, cases=None, *, bootstraps=1):
    if output: output.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=os.getenv("W1_BROWSER"), args=["--no-sandbox"])
        try:
            for width, lang, theme in cases or [(390, "ru", "dark"), (1440, "en", "dark")]:
                ctx = await browser.new_context(viewport={"width": width, "height": 900}, color_scheme=theme, service_workers="block")
                errors, unexpected, apis = [], [], []
                async def local(route):
                    req = route.request
                    u = urlparse(req.url)
                    if u.scheme != "https" or u.netloc != "w3-guest.invalid":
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
                await page.goto(ORIGIN + "/#" + route_name)
                await check(page, width, lang, theme, output)
                assert await page.evaluate("document.documentElement.lang") == lang
                assert await page.evaluate("document.body.dataset.theme") == "dark"
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), "horizontal overflow"
                assert not errors, errors
                assert not unexpected, unexpected
                assert apis == ["/kk/v1/csrf", "/kk/v1/me"] * bootstraps, apis
                await ctx.close()
                print(f"PASS {route_name} {width}px {lang} {theme}: guest route, layout, no outbound calls")
        finally: await browser.close()
