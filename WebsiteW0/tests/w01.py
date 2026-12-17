"""Chromium QA and real screenshots, isolated local demo.
CHROME=/usr/bin/chromium python tests/w01.py
"""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(os.environ.get("W01_ROOT",Path(__file__).resolve().parents[1])).resolve()
OUT=Path(os.environ.get("W01_OUT",ROOT/"w01-screens"))
OUT.mkdir(exist_ok=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.getenv("CHROME") or None,args=["--no-sandbox"])
    for width,height in [(1440,900),(390,844)]:
        p=browser.new_page(viewport={"width":width,"height":height})
        errors=[]
        p.on("pageerror",lambda e: errors.append(str(e)))
        p.on("request",lambda r: errors.append(r.url) if r.url.startswith(("http:","https:")) else None)
        p.set_default_timeout(5000)
        p.on("requestfailed",lambda r: errors.append(r.url[:145]))
        p.goto((ROOT/"index.html").as_uri()+"?dev#settings")
        p.wait_for_function("typeof page==='string' && page==='settings'")
        def capture(name):
            p.evaluate("""async()=>{await document.fonts.ready;await Promise.all([...document.images].filter(x=>x.loading!=='lazy'||x.getBoundingClientRect().top<innerHeight).map(im=>im.decode()))}""")
            assert p.evaluate("document.body.scrollWidth<=innerWidth")
            p.screenshot(path=str(OUT/f"{name}-{width}.png"))
        def go(k):
            p.evaluate("(k)=>location.hash=k",k)
            p.wait_for_function("(k)=>page===k",arg=k)
        def appearance():
            p.locator(".tabs button").nth(1).click()
        appearance()
        for i in range(3):
            for j in range(3):
                p.evaluate(f"chooseStyle({i});chooseMode({j})")
                p.reload()
                p.wait_for_function(f"skin===skinNames[{i}] && theme===modeNames[{j}]")
                appearance()
                assert p.evaluate("document.body.scrollWidth<=innerWidth")
                p.screenshot(path=str(OUT/f"appearance-{width}-{i}-{j}.png"))
                if j==2:
                    for mode in ["light","dark"]:
                        p.emulate_media(color_scheme=mode)
                        p.wait_for_function("(m)=>document.body.dataset.theme===m",arg=mode)
                for route in ["home","dash","overview","builder","advisor","recipe","bond","assets"]:
                    go(route)
                    assert p.evaluate("document.body.scrollWidth<=innerWidth"),(width,i,j,route)
                go("settings")
                appearance()
        p.evaluate("chooseStyle(2);chooseMode(0)")
        go("assets")
        p.fill("#asset-search","Honey Bee")
        assert p.locator(".asset-tile").count()>=2
        p.locator(".asset-tile").first.click()
        assert p.locator("dialog").is_visible()
        p.screenshot(path=str(OUT/f"asset-details-{width}.png"))
        p.locator("dialog .close").click()
        p.fill("#asset-search","")
        p.select_option("#asset-category","Bee Faces")
        assert p.locator(".asset-tile").count()==46
        capture('asset-explorer')
        go("builder")
        p.click('[aria-label=Bee]')
        assert p.locator('[role=option]').count()==46
        p.keyboard.press('Escape')
        capture('hive-builder')
        p.click('[aria-label=Bee]')
        p.fill('dialog input','Honey')
        p.click('[role=option]')
        assert p.evaluate("bees[hive[beeSlot].type]==='Honey'")
        go("settings")
        p.locator(".pickerbtn").click()
        capture('avatar-picker')
        p.locator("dialog .close").click()
        if p.evaluate('inReview'):
            p.locator('.pickerbtn').click()
            p.fill('#avatar-search','Tabby')
            p.locator('[data-pick="bee3d:Tabby Bee"]').click()
            p.locator("dialog button.primary").click()
            p.reload()
            p.wait_for_function("avatar==='bee3d:Tabby Bee'")
            go('assets')
            p.select_option('#asset-category','Bee Portraits')
            capture('portraits')
            p.select_option('#asset-category','Cub Buddy Skins')
            capture('cubs')
            p.select_option('#asset-category','')
            p.select_option('#asset-status','problem')
            assert p.locator('[data-asset-key="amulet:Supreme Stick Bug Amulet"]').count()==1
            go('builder')
            assert not p.locator('[aria-label="Hive Skin"]').count()
            p.locator('.comb button').nth(7).click()
            assert p.evaluate('beeSlot===7')
            p.click('[aria-label=Bee]')
            p.fill('dialog input','Looker')
            p.click('[role=option]')
            assert p.locator('.inspector').inner_text().startswith("Looker")
            p.evaluate('hive=sample();beeSlot=0')
        for route in ["home","dash","overview","recipe","bond","advisor"]:
            go(route)
            capture(route)
            if route=='overview':
                for i,key in enumerate(['inventory','amulets'],1):
                    p.locator('.tabs button').nth(i).click()
                    capture(key)
        assert not errors,errors
        p.close()
    browser.close()
