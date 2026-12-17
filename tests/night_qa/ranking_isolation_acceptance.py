"""W1 absent-source routes and separate W0 demo; intercepted Chromium only."""
import asyncio, json, os, sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.async_api import async_playwright,expect

PLAYERS=("PollenPilot","DeepOrchid","HoneyOrbit","CobaltCub","SnowPetal","MapleLeaf","Duskwing","FuzzyCloud","PepperBee","MossTrail")
HOST="w4-isolation.invalid"

async def run(root):
    w1=root/"kk/w1"
    w0=root/"WebsiteW0"
    packet=(w1/"app.js").read_text()
    assert all(p not in packet for p in PLAYERS),"fixture names in W1 build"
    assert "fixture:alpha" not in packet and "kk.fixture.v1" not in packet
    captures=[]
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
        for lang,width,theme in (("ru",390,"dark"),("en",1440,"light")):
            for leaf in ("rank","player"):
                ctx=await browser.new_context(viewport={"width":width,"height":920},color_scheme=theme,service_workers="block")
                requests=[];errors=[]
                async def local(route):
                    req=route.request;u=urlparse(req.url)
                    requests.append((req.method,u.netloc,u.path))
                    if u.netloc!=HOST:return await route.abort()
                    body={"/":"index.html","/w1/app.js":"app.js","/w1/app.css":"app.css"}.get(u.path)
                    if body and req.method=="GET":return await route.fulfill(path=w1/body)
                    if req.method=="GET" and u.path=="/kk/v1/csrf":return await route.fulfill(json={"csrf":"synthetic"})
                    if req.method=="POST" and u.path=="/kk/v1/me":return await route.fulfill(status=401,json={"error":"guest"})
                    return await route.abort()
                await ctx.route("**/*",local)
                await ctx.add_init_script("localStorage.setItem('kk-lang','"+lang+"')")
                page=await ctx.new_page();page.on("pageerror",lambda e: errors.append(str(e)))
                await page.goto("https://"+HOST+"/#"+leaf)
                main=page.locator("main")
                state=main.locator("[data-state=no-public-source]")
                heading="No verified public source" if lang=="en" else "Нет подтверждённого источника"
                await expect(state.get_by_role("heading",name=heading)).to_be_visible()
                assert await main.locator("input,table,svg polyline,svg polygon,.player,.plot,.follow").count()==0
                content=await main.inner_text()
                assert not any(name in content for name in PLAYERS)
                assert "105.46" not in content and len(await state.locator("dd").all_text_contents())==2
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                if leaf=="player":
                    await main.locator("a[href='/#rank']").click()
                    await expect(state).to_have_count(1)
                    assert page.url.endswith("#rank")
                expected=sorted([("GET",HOST,"/"),("GET",HOST,"/w1/app.js"),("GET",HOST,"/w1/app.css"),("GET",HOST,"/kk/v1/csrf"),("POST",HOST,"/kk/v1/me")])
                assert sorted(requests)==expected and not errors,(requests,errors)
                captures.append(f"W1 {leaf} {lang} {width}px absent and zero provider calls")
                await ctx.close()
        # Separate HTML/JS W0 remains a demonstration, with guarded connect-src.
        ctx=await browser.new_context(service_workers="block")
        reqs=[];errors=[]
        async def local_demo(route):
            req=route.request;u=urlparse(req.url);p=w0/("index.html" if u.path=="/" else u.path.lstrip("/"))
            reqs.append((req.method,u.netloc,u.path))
            if req.method=="GET" and u.netloc==HOST and p.parent==w0 and p.suffix in (".html",".js",".css") and p.is_file():
                return await route.fulfill(path=p)
            return await route.abort()
        await ctx.route("**/*",local_demo)
        page=await ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        await page.goto("https://"+HOST+"/#rank")
        await expect(page.get_by_text("Демо · 10 игроков",exact=True)).to_be_visible()
        await expect(page.get_by_role("button",name="#1 PollenPilot 105.46 T",exact=True)).to_be_visible()
        await page.goto("https://"+HOST+"/#player")
        await expect(page.get_by_role("heading", name=PLAYERS[0], exact=True)).to_be_visible()
        assert "connect-src 'none'" in await page.locator("meta[http-equiv=Content-Security-Policy]").get_attribute("content")
        assert not errors and all(method=="GET" and host==HOST and not path.startswith("/kk/") for method,host,path in reqs)
        captures.append("W0 standalone retains explicit demo labels, sample players and disabled connections")
        await ctx.close();await browser.close()
    print(json.dumps({"checks":captures},indent=2))

if __name__=="__main__":
    asyncio.run(run(Path(sys.argv[1] if len(sys.argv)>1 else ".").resolve()))
