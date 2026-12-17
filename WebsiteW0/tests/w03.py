"""Paired Chromium captures, same viewport and device scale for each revision."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright

out = Path("proof/w03")
out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for width,dpr in [(390,3),(1440,2)]:
        for version,root in [("before",Path(os.environ["W03_BASE"])),("after",Path.cwd())]:
            p = browser.new_page(viewport={"width":width,"height":844 if width==390 else 1000},
                device_scale_factor=dpr,is_mobile=width==390,has_touch=width==390)
            p.goto((root/"index.html").as_uri())
            p.evaluate("en=true;chooseStyle(0);chooseMode(0)")
            for route in ["home","dash","bond","overview","recipe","product"]:
                p.evaluate("k=>location.hash=k",route)
                p.wait_for_function("k=>page===k",arg=route)
                p.evaluate("Promise.all(Array.from(document.images,i=>i.decode()))")
                p.wait_for_timeout(300)
                stem = out/f"{version}-{width}-{route}"
                p.screenshot(path=str(stem)+".png",full_page=True)
                if route in ["dash","bond"]:
                    element = p.locator(".account" if route=="dash" else "section:has(h2:text-is('Treats'))").first
                    element.screenshot(path=str(stem)+"-detail.png",timeout=3000)
                if version=="after" and route in ["dash","bond"]:
                    assert p.locator('.legacy-game').count()==0
                    assert p.evaluate("""Array.from(document.querySelectorAll('.meta img,img[alt="Treat"]')).every(i=>i.naturalWidth===420)""")
                    assert p.evaluate("""Array.from(document.querySelectorAll('.rate svg')).every(i=>{
                       const a=i.getBoundingClientRect(),b=i.parentElement.getBoundingClientRect();
                       return Math.abs(a.top+a.height/2-b.top-b.height/2)<1
                    })""")
            p.close()
    browser.close()
