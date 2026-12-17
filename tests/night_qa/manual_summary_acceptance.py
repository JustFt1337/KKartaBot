"""Profile-summary opt-in, request bound, and stale-result isolation in Chromium fixture."""
import asyncio, json, os, sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.async_api import async_playwright,expect
from live_acceptance import Fixture,user

PIDS={"pa":"Amber","pb":"Birch","pc":"Cedar","pd":"Dogwood","pe":"Unassigned"}
SID="1"*32

class SummaryFixture(Fixture):
    def __init__(self,dir,enabled=True):
        super().__init__(dir,lab=enabled)
        self.calls=[]
        self.prefs={pid:{"stats":pid!="pb","rev":1} for pid in PIDS}
        self.hold=None;self.wait=asyncio.Event();self.started=asyncio.Event()
        self.status={}
        self.replace={}

    async def route(self,route):
        req=route.request; q=urlparse(req.url)
        if q.path=="/kk/v1/me" and q.netloc=="karta.test":
            return await route.fulfill(json=user(self.lab)|{"profiles":[
                {"pid":pid,"name":name,"active":int(pid!="pe"),"roblox":None}
                for pid,name in PIDS.items()]})
        if q.netloc!="karta.test" or not q.path.startswith("/kk/v2/"):
            return await super().route(route)
        body=req.post_data_json; op=q.path.split("/")[-1];pid=body["pid"];self.calls.append((op,pid,body))
        assert req.method=="POST" and pid in PIDS
        code=200
        if op=="preferences":data=self.prefs[pid]
        elif op=="latest":
            code=self.status.get(pid,200)
            data={"rows":[dict(pid=self.replace.get(pid,pid),at=1797537600,sid=SID,
                honey="999999999999999999999999999999" if pid=="pa" else "0",
                fresh=pid=="pa",session=dict(sid=SID,net="0",honey_hour=None))],
                "rev":self.prefs[pid]["rev"],"next_cursor":None}
            if self.hold==pid:
                self.started.set();await self.wait.wait()
        else: raise AssertionError((op,body))
        await route.fulfill(status=code,json=data)

    async def manager(self,b):
        await self.open(b,viewport={"width":360,"height":780})
        panel=self.page.locator("[data-live=manual-summary]")
        await panel.get_by_role("button",name="Choose profiles").click()
        return panel

    async def check(self):
        await self.ctx.close()
        assert not self.errors and not self.unexpected,(self.errors,self.unexpected)
        assert all(data==({"pid":pid,"limit":1} if op=="latest" else {"pid":pid}) for op,pid,data in self.calls)

async def run(build):
  evidence=[]
  async with async_playwright() as pw:
    browser=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
    try:
        # Lab-disabled visitors get no controls or v2 requests.
        f=SummaryFixture(build,False);await f.open(browser)
        assert not await f.page.locator("[data-live=manual-summary]").count() and not f.calls
        await f.check();evidence+=["disabled-lab-no-summary-or-reads"]

        # Opening/selecting is not a request, max three, and per-profile reads are bounded.
        f=SummaryFixture(build);panel=await f.manager(browser);await f.page.clock.install()
        assert not await panel.get_by_role("checkbox",name="Unassigned").count()
        for name in ("Amber","Birch","Cedar"):await panel.get_by_role("checkbox",name=name).check()
        assert await panel.get_by_role("checkbox",name="Dogwood").is_disabled()
        await f.page.clock.fast_forward(180000);assert not f.calls
        await panel.get_by_role("button",name="Refresh selected cards").click()
        await expect(panel.get_by_role("status")).to_contain_text("one-time read")
        assert [(op,pid) for op,pid,_ in f.calls]==[
            ("preferences","pa"),("latest","pa"),("preferences","pb"),
            ("preferences","pc"),("latest","pc"),
            ("preferences","pa"),("preferences","pb"),("preferences","pc")]
        ready=f.page.locator('.account [data-summary-state="ready"]')
        await expect(ready).to_have_count(2)
        await expect(f.page.locator(".account").filter(has_text="Amber").locator(".summary-readout")).to_contain_text("999,999,999,999,999,999,999,999,999,999")
        await expect(f.page.locator(".account").filter(has_text="Birch").locator(".summary-readout")).to_contain_text("Statistics off")
        await expect(f.page.locator(".account").filter(has_text="Cedar").locator(".summary-readout dd").first).to_have_text("0")
        assert await f.page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        cnt=len(f.calls);await f.page.clock.fast_forward(180000);assert len(f.calls)==cnt
        await f.page.evaluate("""Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>window.__visibility??'visible'}); window.setVisible=(v)=>{window.__visibility=v;document.dispatchEvent(new Event('visibilitychange'))}""")
        await f.page.evaluate("window.setVisible('hidden')");await expect(ready).to_have_count(0)
        await f.page.evaluate("window.setVisible('visible')");await f.page.clock.fast_forward(180000);assert len(f.calls)==cnt
        await f.check();evidence+=["selection-explicit-and-bounded","assigned-only","consent-off-prevents-latest","sequential-revision-recheck","exact-zero-and-large","no-background-poll","hidden-clears-no-auto-resume","mobile-no-overflow"]

        # No partial publish while another profile's read is in flight.
        f=SummaryFixture(build);f.hold="pc";panel=await f.manager(browser)
        for name in ("Amber","Cedar"):await panel.get_by_role("checkbox",name=name).check()
        await panel.get_by_role("button",name="Refresh selected cards").click()
        await asyncio.wait_for(f.started.wait(),3.0)
        await expect(f.page.locator(".summary-readout")).to_have_count(0)
        f.prefs["pa"]={"stats":False,"rev":2};f.wait.set()
        await expect(panel.get_by_role("status")).to_contain_text("Permissions changed")
        await expect(f.page.locator(".summary-readout")).to_have_count(0)
        await f.check();evidence+=["no-partial-publish","revoked-earlier-profile-clears-entire-group"]

        # Changing the selection aborts the group and rejects the late result.
        f=SummaryFixture(build);f.hold="pa";panel=await f.manager(browser)
        await panel.get_by_role("checkbox",name="Amber").check()
        await panel.get_by_role("button",name="Refresh selected cards").click()
        await asyncio.wait_for(f.started.wait(),3.0)
        await panel.get_by_role("checkbox",name="Amber").uncheck()
        await panel.get_by_role("checkbox",name="Cedar").check()
        f.wait.set()
        await panel.get_by_role("button",name="Refresh selected cards").click()
        await expect(f.page.locator(".summary-readout")).to_have_count(1)
        assert not await f.page.locator(".account").filter(has_text="Amber").locator(".summary-readout").count()
        await f.check();evidence+=["late-aborted-group-not-rendered"]

        for code,wrong,text in ((403,False,"unavailable"),(200,True,"could be read")):
            f=SummaryFixture(build);f.status["pc"]=code
            if wrong:f.replace["pc"]="pd"
            panel=await f.manager(browser)
            for name in ("Amber","Cedar"):await panel.get_by_role("checkbox",name=name).check()
            await panel.get_by_role("button",name="Refresh selected cards").click()
            await expect(panel.get_by_role("status")).to_contain_text(text)
            await expect(f.page.locator(".summary-readout")).to_have_count(0)
            await f.check();evidence+=["foreign-row-clears-group" if wrong else "403-clears-group"]
    finally:await browser.close()
  print(json.dumps({"passed":len(evidence),"checks":evidence,"transport":"intercepted synthetic owner API only"},indent=2))

if __name__=="__main__":
    asyncio.run(run(Path(sys.argv[1]).resolve()))
