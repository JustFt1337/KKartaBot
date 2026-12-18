"""Dark-only acceptance: synthetic Chromium sessions; never reach external hosts or write account settings."""
import argparse, asyncio, json, os, sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.async_api import async_playwright
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"night_qa"))
from live_acceptance import user

async def run(build):
    failed=[]
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
        for signed in (False,True):
            for old,width in (("dark",390),("system",768),("light",1280),("system",1440)):
                legacy=dict(theme=old,skin="Graphite",numbers="ru-RU",motion=False,hives=False,statistics=False,collections=False)
                ctx=await browser.new_context(color_scheme="light",viewport=dict(width=width,height=900),service_workers="block")
                requests=[]; errors=[]
                async def route(r):
                    url=urlparse(r.request.url)
                    if url.hostname!="karta.test": errors.append(url.hostname); return await r.abort()
                    if url.path.startswith("/kk/"):
                        requests.append(url.path)
                        if url.path=="/kk/v1/csrf":return await r.fulfill(json={"csrf":"local-test"})
                        if url.path=="/kk/v1/me":return await r.fulfill(status=200 if signed else 401,json={**user(False),"appearance":legacy} if signed else {})
                        return await r.fulfill(status=404,json={})
                    file=build/("index.html" if url.path=="/" else Path(url.path).name)
                    if file.is_file():return await r.fulfill(path=file)
                    return await r.fulfill(status=404)
                await ctx.route("**/*",route)
                await ctx.add_init_script("localStorage.setItem('kk-theme',"+json.dumps(json.dumps(legacy))+");")
                p=await ctx.new_page(); p.on("pageerror",lambda e: errors.append(str(e)))
                await p.goto("https://karta.test/")
                await p.wait_for_function("document.body.dataset.theme")
                for scheme in ("light","dark","light"):
                    await p.emulate_media(color_scheme=scheme)
                    await p.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                    theme=await p.locator("body").get_attribute("data-theme")
                    if theme!="dark":failed.append((signed,old,width,scheme,theme))
                assert not errors,errors
                assert set(requests)<={"/kk/v1/csrf","/kk/v1/me"},requests
                await ctx.close()
        await browser.close()
    assert not failed,failed
    print("PASS 8 legacy guest/member Chromium sessions; 24 theme checks, no preference writes.")
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("build",type=Path);asyncio.run(run(a.parse_args().build))
