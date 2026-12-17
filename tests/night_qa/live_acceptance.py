"""Independent W2.4 browser contract test. Synthetic responses only (no live server)."""
import argparse, asyncio, json, os
from pathlib import Path
from urllib.parse import urlparse
from playwright.async_api import async_playwright, expect

BASE="https://karta.test"
BIG="10000000000000000000000001"
SECRET_LABEL="99000000000000000000000041"

def user(lab, en=True):
    return {"telemetry_lab":lab,"username":"qa_fixture","kkid":1004,"role":"user","email":"qa@example.invalid","telegram":None,"display":"QA","avatar":"","badges":[],"lang":"en" if en else "ru","tz":"UTC","bio":"","public":0,"state":"active","appearance":None,
        "profiles":[{"pid":"pa","name":"Amber","active":1,"roblox":None},{"pid":"pb","name":"Birch","active":1,"roblox":None},{"pid":"pc","name":"Closed","active":0,"roblox":None}],
        "devices":[],"license":{"slots":3,"status":"active","ends":None,"features":["stats"]}}
def prefs(rev=1,stats=True,bag=True):
    return dict(rev=rev,stats=stats,bag=bag,diagnostics=False,history=False,inventory=False)
def latest(pid, val=BIG, *, rev=1, fresh=True):
    return {"rev":rev,"next_cursor":None,"rows":[dict(pid=pid,sid="a"*32,at=1797540000,honey=val,pollen="0",capacity=None,bag_percent=None,fresh=fresh,session={"ended":None,"net":"0","honey_hour":None,"coverage":None})]}

class Fixture:
    def __init__(self, base, lab=True, lang="en"):
        self.base=base; self.lab=lab; self.lang=lang
        self.apis=[]; self.unexpected=[]; self.errors=[]; self.requests=[]
        self.latest=lambda p:(200,latest(p)); self.prefs=lambda p:(200,prefs())
        self.gate=None; self.pending=asyncio.Event()
    async def route(self,route):
        req=route.request; url=urlparse(req.url)
        if url.netloc!="karta.test":
            self.unexpected.append(url.netloc); return await route.abort()
        p=url.path
        if p.startswith("/kk/"):
            payload=req.post_data_json or {}; pid=payload.get("pid","")
            self.apis.append((req.method,p,pid,payload))
            if p=="/kk/v1/csrf": code,data=200,{"csrf":"fixture-only"}
            elif p=="/kk/v1/me": code,data=200,user(self.lab,self.lang=="en")
            elif p=="/kk/v2/preferences": code,data=self.prefs(pid)
            elif p=="/kk/v2/latest":
                code,data=self.latest(pid)
                if self.gate and pid=="pa":
                    self.pending.set(); await self.gate.wait()
            else:
                self.unexpected.append(p); code,data=404,{"error":"unrecognized_fixture_route"}
            try: return await route.fulfill(status=code,json=data)
            except Exception:
                if req.failure or self.gate: return
                raise
        name="index.html" if p=="/account" else p.removeprefix("/w1/") if p.startswith("/w1/") else ""
        if name in {"index.html","app.js","app.css"}:
            return await route.fulfill(path=self.base/name,content_type={"index.html":"text/html","app.js":"text/javascript","app.css":"text/css"}[name])
        # Do not include third-party review imagery in test or exports.
        return await route.fulfill(status=404,body="")
    async def open(self,b,*,viewport=None):
        self.ctx=await b.new_context(viewport=viewport or {"width":1200,"height":820},service_workers="block")
        await self.ctx.route("**/*",self.route)
        self.page=pg=await self.ctx.new_page(); pg.set_default_timeout(5000)
        pg.on("pageerror",lambda e:self.errors.append(str(e)))
        await pg.goto(BASE+"/account"); await pg.locator(".account").first.wait_for()
        return pg
    async def pick(self,name):
        p=self.page
        if await p.locator(".account").count(): await p.locator(".account").filter(has_text=name).click()
        else:
            await p.locator(".heading button.select").click()
            await p.get_by_role("option",name=name,exact=True).click()
    def panel(self): return self.page.locator('[data-live="overview"]')
    def metric(self,name): return self.panel().locator("dl div").filter(has=self.page.get_by_text(name,exact=True)).locator("dd")
    async def close(self):
        await self.ctx.close()
        assert not self.unexpected,self.unexpected
        assert not self.errors,self.errors
        v2=[q for q in self.apis if q[1].startswith("/kk/v2/")]
        assert all(method=="POST" and p in {"/kk/v2/preferences","/kk/v2/latest"} for method,p,_,_ in v2),v2
        assert all(body==({"pid":pid,"limit":1} if p.endswith("latest") else {"pid":pid}) for _,p,pid,body in v2),v2

async def run(build):
  res=[]
  async with async_playwright() as pw:
    b=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
    try:
        # Lab off, and unassigned profile: neither requests data nor offers an active panel.
        for enabled,name in [(False,"Amber"),(True,"Closed")]:
            f=Fixture(build,lab=enabled); await f.open(b); await f.pick(name)
            await expect(f.page.get_by_role("heading",name=name,exact=True)).to_be_visible()
            assert await f.panel().count()==0
            assert not any("/v2/" in r[1] for r in f.apis)
            await f.close()
        res.extend(["lab-off-no-v2","unassigned-profile-no-v2"])

        # Coverage + no data + error distinction and mobile layout.
        f=Fixture(build); pg=await f.open(b,viewport={"width":360,"height":800}); await f.pick("Amber")
        await expect(f.metric("Honey balance")).to_have_text(f"{int(BIG):,}")
        await expect(f.metric("Pollen")).to_have_text("0")
        await expect(f.metric("Net honey per hour")).to_have_text("—")
        await expect(f.metric("Session net")).to_have_text("0")
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        f.latest=lambda p:(200,latest(p,"0",fresh=False)); await f.panel().get_by_role("button",name="Refresh").click()
        await expect(f.metric("Honey balance")).to_have_text("0"); await expect(f.panel().get_by_text("Stale observation",exact=True)).to_be_visible()
        f.latest=lambda p:(200,dict(rev=1,rows=[],next_cursor=None)); await f.panel().get_by_role("button",name="Refresh").click()
        await expect(f.panel().get_by_role("status")).to_contain_text("No observations yet")
        await f.close(); res.extend(["exact-large-integer","unknown-vs-zero","stale-vs-offline","empty-vs-zero","mobile-no-overflow"])

        # Permission/consent gate and wrong profile: never display any owner sample.
        f=Fixture(build); f.prefs=lambda p:(200,prefs(stats=False,bag=False)); await f.open(b); await f.pick("Amber")
        await expect(f.panel().get_by_role("status")).to_contain_text("uploads are off")
        assert not any(q[1].endswith("/latest") for q in f.apis)
        await f.close(); res+=["opt-out-no-latest"]
        f=Fixture(build); f.latest=lambda p:(200,latest("other",SECRET_LABEL)); await f.open(b); await f.pick("Amber")
        await expect(f.panel().get_by_role("status")).to_contain_text("No values are displayed")
        assert not await f.panel().locator("dd").count()
        await f.close(); res+=["mismatched-row-rejected"]

        # Verify a consent change during a read is visible before a stale row can be painted.
        f=Fixture(build); reads=0
        def flipping(pid):
            nonlocal reads
            reads+=1; return 200,prefs(rev=1 if reads==1 else 2,stats=reads==1,bag=reads==1)
        f.prefs=flipping; f.latest=lambda p:(200,latest(p,SECRET_LABEL,rev=2))
        await f.open(b); await f.pick("Amber")
        await expect(f.panel().get_by_role("status")).to_contain_text("uploads are off")
        assert reads==2 and not await f.panel().locator("dd").count()
        await f.close();res+=["consent-revision-race"]

        # Old profile response arrives after selection B. Never replaces B.
        f=Fixture(build); f.gate=asyncio.Event()
        f.latest=lambda p:(200,latest(p,SECRET_LABEL if p=="pa" else "27"))
        await f.open(b); await f.pick("Amber"); await asyncio.wait_for(f.pending.wait(),3.0)
        await f.pick("Birch"); await expect(f.metric("Honey balance")).to_have_text("27")
        f.gate.set(); await f.page.wait_for_timeout(100)
        await expect(f.metric("Honey balance")).to_have_text("27")
        await f.close();res+=["late-profile-response-ignored"]

        # Simulated visibility changes and controlled clock; no hidden polling, recheck after return.
        f=Fixture(build); pg=await f.open(b); await pg.clock.install()
        await pg.evaluate("""Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>window.__visibility??'visible'}); window.setVisible=(v)=>{window.__visibility=v;document.dispatchEvent(new Event('visibilitychange'))}""")
        await pg.evaluate("window.setVisible('hidden')"); await f.pick("Amber")
        await pg.clock.fast_forward(90000)
        assert not any(q[1].startswith("/kk/v2/") for q in f.apis)
        await pg.evaluate("window.setVisible('visible')"); await expect(f.metric("Pollen")).to_have_text("0")
        baseline=len(f.apis)
        await pg.evaluate("window.setVisible('hidden')"); await pg.clock.fast_forward(90000)
        assert len(f.apis)==baseline
        f.latest=lambda p:(403,{"error":"profile"}); await pg.evaluate("window.setVisible('visible')")
        await expect(f.panel().get_by_role("status")).to_contain_text("no longer have access")
        n=len(f.apis); await pg.clock.fast_forward(90000); assert len(f.apis)==n
        assert not await f.panel().locator("dd").count()
        await f.close();res+=["hidden-mount-no-fetch","hidden-tab-no-poll","visible-revalidates","forbidden-clears-data-and-stops"]
    finally: await b.close()
  return res
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("build",type=Path);args=p.parse_args()
    res=asyncio.run(run(args.build.resolve()));print(json.dumps({"passed":len(res),"checks":res,"data":"synthetic intercepted HTTP","browser":"Chromium"},indent=2))

