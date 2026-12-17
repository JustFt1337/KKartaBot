"""Independent W2.4 range-pagination and historical consent checks on a synthetic owner API."""
import asyncio, json, os, sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.async_api import async_playwright,expect
from live_acceptance import Fixture, prefs, latest
T=1797537600
SIDS=["a"*32,"b"*32]
def row(sid,at):return dict(sid=sid,started=at-4000,last_at=at,ended=at+1,net="0",honey_hour="0")
class HistoryFixture(Fixture):
    def __init__(self,dir):
        super().__init__(dir)
        self.rows=[row(SIDS[0],T),row(SIDS[1],T-7200)]
        self.allowed=True; self.rev=3; self.next=None; self.calls=[]; self.rangefn=self.raw
    def raw(self,b):
        start=b["from"]; sid=b["sid"]
        if b["step"]=="hour":
            return [{"sid":sid,"at":start+3600,"last_at":start+3603,"last":"9"}]
        return [{"sid":sid,"at":start+d,"honey":v} for d,v in [(0,"0"),(8,"1"),(10,None),(15,"4"),(500,"5")]]
    async def route(self,route):
        req=route.request; path=urlparse(req.url).path
        if not path.startswith("/kk/v2/"):return await super().route(route)
        assert req.method=="POST"
        body=req.post_data_json; op=path.split("/")[-1];self.calls.append((op,body))
        assert body["pid"]=="pa" and op in {"preferences","latest","sessions-list","range"},(op,body)
        if op=="preferences":data=prefs(rev=self.rev)|{"history":self.allowed}
        elif op=="latest":data=latest("pa",rev=self.rev)
        elif op=="sessions-list":
            assert body["limit"]==25
            data={"rows":self.rows if body["cursor"]==0 else [],"rev":self.rev,"next_cursor":self.next if body["cursor"]==0 else None}
        else:
            assert body["limit"]==500 and body["sid"] in SIDS and body["to"]>body["from"]
            data={"rows":self.rangefn(body),"rev":self.rev,"next_cursor":None}
        return await route.fulfill(json=data)
    async def tab(self,b):
        await self.open(b);await self.pick("Amber")
        await self.page.get_by_role("button",name="Sessions",exact=True).click()
        return self.page.locator('[data-live="history"]')
    async def finish(self):
        await self.ctx.close(); assert not self.errors and not self.unexpected,(self.errors,self.unexpected)
async def run(build):
  res=[]
  async with async_playwright() as pw:
    b=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
    try:
        # Valid session metadata but no elected history. Chart must not query or infer history.
        f=HistoryFixture(build);f.allowed=False; panel=await f.tab(b)
        await expect(panel.get_by_role("status")).to_contain_text("History is off")
        assert not any(k in {"range","sessions-list"} for k,_ in f.calls)
        await f.finish();res+=["no-history-consent-no-list-or-range"]
        # A null gap and a >60s gap must not get geometric connections. Cursor accepts keyboard.
        f=HistoryFixture(build);panel=await f.tab(b)
        await panel.locator("svg.honey-plot,svg[aria-label='Observed honey balance']").wait_for()
        assert await panel.locator("circle.honey-point").count()==4
        d=await panel.locator("path.honey-curve").get_attribute("d");assert d.count("M")==1 and d.count("L")==1,d
        slider=panel.get_by_role("slider");await slider.focus();await slider.press("Home");await slider.press("ArrowRight");await slider.press("ArrowRight")
        await expect(panel.locator("[data-selected-point]")).to_contain_text("Not measured")
        await panel.locator("select").select_option(SIDS[1])
        await expect(panel.locator("circle.honey-point")).to_have_count(4)
        verify=[v for op,v in f.calls if op=="range"][-1]
        assert verify["sid"]==SIDS[1] and verify["to"]==T-7200+1 and verify["to"]-verify["from"]==900,verify
        await panel.get_by_role("button",name="24 hours").click();await expect(panel.locator("circle.honey-point")).to_have_count(1)
        h=[v for op,v in f.calls if op=="range"][-1]
        assert h["step"]=="hour" and h["to"]%3600==0 and h["to"]-h["from"]==86400,h
        res+=["raw-null-and-long-gap-not-joined","keyboard-null-inspection","selected-session-scope","half-open-raw-period","utc-hour-aggregation"]
        # Owner alters consent in another tab; next read invalidates old selector and chart.
        f.allowed=False;f.rev+=1
        await panel.get_by_role("button",name="7 days").click()
        await expect(panel.get_by_role("status")).to_contain_text("History is off")
        assert not await panel.locator("select,svg[aria-label='Observed honey balance']").count()
        await f.finish();res+=["historical-consent-revoked-clears-past-session"]
        # Clamp payload page sizes from a malformed origin instead of rendering unbounded work.
        f=HistoryFixture(build);f.rows=[row(f"{n:032x}",T) for n in range(26)];panel=await f.tab(b)
        await expect(panel.get_by_role("status")).to_contain_text("History could not be loaded")
        assert not any(op=="range" for op,_ in f.calls)
        await f.finish();res+=["over-limit-session-page-rejected"]
        f=HistoryFixture(build)
        f.rangefn=lambda bb:[dict(sid=bb["sid"],at=bb["from"]+n,honey=str(n)) for n in range(501)]
        panel=await f.tab(b);await expect(panel.get_by_role("status")).to_contain_text("History could not be loaded")
        assert not await panel.locator("svg[aria-label='Observed honey balance']").count()
        await f.finish();res+=["over-limit-sample-page-rejected"]
    finally:await b.close()
  print(json.dumps({"passed":len(res),"checks":res,"data":"intercepted synthetic owner API; real Chromium"},indent=2))
if __name__=="__main__":asyncio.run(run(Path(sys.argv[1]).resolve()))

