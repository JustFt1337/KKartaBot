"""W2.7 explicit-open notebook; Chromium intercepted synthetic owner responses."""
import asyncio, json, os, sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.async_api import async_playwright,expect
from live_acceptance import Fixture,prefs,latest

PROFILE_A="pa"; PROFILE_B="pb"
T=1797537600

def row(pid,items,kind="inventory",at=T,sid="a"*32):
    return dict(pid=pid,sid=sid,at=at,expires=at+86400,kind=kind,items=items)

class InventoryFixture(Fixture):
    def __init__(self,dir):
        super().__init__(dir)
        self.calls=[]
        self.flags=dict(stats=True,history=True,inventory=True,diagnostics=False)
        self.rev=3; self.page_rev=None; self.status=200
        self.rows={PROFILE_A:[row(PROFILE_A,{"1":0,"2":2147483647}),row(PROFILE_A,{},kind="collections")],
                   PROFILE_B:[row(PROFILE_B,{"3":7})]}
        self.wait=asyncio.Event();self.started=asyncio.Event();self.hold_pid=None

    async def route(self,route):
        req=route.request; path=urlparse(req.url).path
        if not path.startswith("/kk/v2/"):return await super().route(route)
        body=req.post_data_json; op=path.split("/")[-1];pid=body["pid"];self.calls.append((op,pid,body))
        assert req.method=="POST" and pid in self.rows
        code=200
        if op=="preferences":data=prefs(rev=self.rev)|self.flags
        elif op=="latest":data=latest(pid,rev=self.rev)
        elif op=="snapshots":
            assert body=={"pid":pid,"cursor":0,"limit":2}
            code=self.status
            data={"rows":self.rows[pid],"rev":self.rev if self.page_rev is None else self.page_rev,"next_cursor":None}
            if self.hold_pid==pid:
                self.started.set(); await self.wait.wait()
        else:raise AssertionError((op,body))
        await route.fulfill(status=code,json=data)

    async def inventory(self,b,*,clock=False):
        await self.open(b,viewport={"width":360,"height":780})
        if clock:await self.page.clock.install()
        await self.pick("Amber")
        await self.page.get_by_role("button",name="Inventory",exact=True).click()
        return self.page.locator('[data-live="snapshots"]')

    def requested(self):return [(op,pid,body) for op,pid,body in self.calls if op=="snapshots"]

    async def cleanup(self):
        await self.ctx.close()
        assert not self.unexpected and not self.errors,(self.unexpected,self.errors)

async def run(build):
  evidence=[]
  async with async_playwright() as pw:
    browser=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
    try:
        # Visiting the Inventory tab, including an idle interval, is not permission to read.
        f=InventoryFixture(build);panel=await f.inventory(browser,clock=True)
        await expect(panel.get_by_role("button",name="Show snapshots")).to_be_visible()
        await f.page.clock.fast_forward(75000)
        assert not f.requested()
        await panel.get_by_role("button",name="Show snapshots").click()
        count=panel.locator("tbody tr").filter(has=f.page.get_by_role("rowheader",name="1",exact=True)).locator("td")
        await expect(count).to_have_text("0")
        await expect(panel.locator("tbody tr").nth(1).locator("td")).to_have_text("2,147,483,647")
        await panel.get_by_role("searchbox",name="Exact ID").fill("3")
        await expect(panel.get_by_role("status")).to_contain_text("count is unknown")
        await expect(panel.locator("table")).to_have_count(0)
        await panel.get_by_role("button",name="Collections",exact=True).click()
        await expect(panel.get_by_text("Completeness is unknown.",exact=False)).to_be_visible()
        assert len(f.requested())==1
        await expect(panel.get_by_text("not a change log",exact=False)).to_be_visible()
        assert await f.page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        await panel.get_by_role("button",name="Hide snapshots").click()
        await f.page.clock.fast_forward(75000)
        assert len(f.requested())==1 and not await panel.locator("[data-snapshot-kind]").count()
        await f.cleanup()
        evidence+=["explicit-open-no-preload","real-zero-and-max","missing-id-unknown","accepted-empty-map-coverage-unknown","no-second-request-on-kind-change","latest-only-no-fake-history","close-stops-poll","360px-layout"]

        # Every one of the three preferences is required, independent of diagnostics.
        for key in ("stats","history","inventory"):
            f=InventoryFixture(build);f.flags[key]=False;f.flags["diagnostics"]=True
            panel=await f.inventory(browser);await panel.get_by_role("button",name="Show snapshots").click()
            await expect(panel.get_by_role("status")).to_contain_text("No permission")
            assert not f.requested()
            await f.cleanup()
        evidence+=["three-independent-required-flags"]

        # A response with a later revision, or a foreign profile, is never painted.
        f=InventoryFixture(build);f.page_rev=4;panel=await f.inventory(browser)
        await panel.get_by_role("button",name="Show snapshots").click()
        await expect(panel.get_by_role("status")).to_contain_text("permissions changed")
        await expect(panel.locator("tbody")).to_have_count(0)
        f.page_rev=None;f.rows[PROFILE_A]=[row(PROFILE_B,{"12":18})]
        await panel.get_by_role("button",name="Refresh snapshots").click()
        await expect(panel.get_by_role("alert")).to_contain_text("No snapshots are displayed")
        await expect(panel.locator("tbody")).to_have_count(0)
        await f.cleanup()
        evidence+=["revision-race","foreign-row-rejected"]

        # When the old profile's response arrives late, a new profile starts CLOSED.
        f=InventoryFixture(build);f.hold_pid=PROFILE_A;panel=await f.inventory(browser)
        await panel.get_by_role("button",name="Show snapshots").click()
        await asyncio.wait_for(f.started.wait(),3.0)
        await f.pick("Birch")
        if not await panel.count():
            await f.page.get_by_role("button",name="Inventory",exact=True).click()
        await expect(panel.get_by_role("button",name="Show snapshots")).to_be_visible()
        f.wait.set()
        assert not any(pid==PROFILE_B for _,pid,_ in f.requested())
        await panel.get_by_role("button",name="Show snapshots").click()
        await expect(panel.locator("tbody tr")).to_have_count(1)
        await expect(panel.locator("tbody tr td")).to_have_text("7")
        # A refresh after the latest snapshot disappears does not retain prior values.
        f.rows[PROFILE_B]=[];f.rev+=1
        await panel.get_by_role("button",name="Refresh snapshots").click()
        await expect(panel.get_by_role("status")).to_contain_text("Counts are unknown")
        await expect(panel.locator("tbody")).to_have_count(0)
        f.flags["inventory"]=False;f.rev+=1
        count=len(f.requested())
        await panel.get_by_role("button",name="Refresh snapshots").click()
        await expect(panel.get_by_role("status")).to_contain_text("No permission")
        assert len(f.requested())==count
        await f.cleanup()
        evidence+=["late-old-profile-isolated","new-profile-needs-explicit-open","old-values-reset-when-removed","opt-out-stops-next-read"]
    finally:await browser.close()
  print(json.dumps({"passed":len(evidence),"checks":evidence,"transport":"intercepted synthetic owner API only"},indent=2))

if __name__=="__main__":
    asyncio.run(run(Path(sys.argv[1]).resolve()))
