"""Independent session-comparison checks; Chromium and intercepted synthetic API only."""
import asyncio, os, sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.async_api import async_playwright,expect
from live_acceptance import Fixture,prefs,latest

A,B,C,D,E=[k*32 for k in "abcde"]
T=1797537600

def row(s, balance,net,rate,n):
    return dict(sid=s,started=T-1000,last_at=T,ended=T+1,balance=balance,net=net,honey_hour=rate,elapsed=n)

class CompareFixture(Fixture):
    def __init__(self,dir):
        super().__init__(dir)
        self.calls=[]
        self.rows={'pa':[row(A,'999999999999999999999999999999',None,None,93),row(B,'0','-1','1.23456789012345',0)],
                   'pb':[row(C,'5','1','1234',0),row(D,'8','3','2345',100)]}
        self.rev=3
        self.wait=asyncio.Event();self.started=asyncio.Event()

    async def route(self,route):
        req=route.request; path=urlparse(req.url).path
        if not path.startswith("/kk/v2/"):return await super().route(route)
        body=req.post_data_json; op=path.split("/")[-1];pid=body["pid"];self.calls.append((op,pid,body))
        assert req.method=="POST" and pid in self.rows
        if op=="preferences":data=prefs(rev=self.rev)|{"history":True}
        elif op=="latest":data=latest(pid,rev=self.rev)
        elif op=="sessions-list":
            if body["cursor"]==2:
                assert pid=="pa"
                self.started.set(); await self.wait.wait()
                data={"rows":[row(E,'7','0','0',0)],"rev":self.rev,"next_cursor":None}
            else:
                data={"rows":self.rows[pid],"rev":self.rev,"next_cursor":2 if pid=="pa" else None}
        elif op=="range":
            assert body["sid"] in {r['sid'] for r in self.rows[pid]} | ({E} if pid=="pa" else set()),(pid,body)
            data={"rows":[],"rev":self.rev,"next_cursor":None}
        else: raise AssertionError((op,body))
        await route.fulfill(json=data)

async def run(build):
    f=CompareFixture(build)
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
        p=await f.open(browser,viewport={"width":360,"height":780})
        hist=p.locator('[data-live="history"]')
        cmp=hist.locator('[data-live="compare"]')
        await f.pick("Amber")
        await p.get_by_role("button",name="Sessions",exact=True).click()
        await expect(hist.get_by_text("No observations in this period.")).to_be_visible(timeout=5000)
        n=len(f.calls)
        await cmp.get_by_role("button",name="Compare two sessions").click()
        await expect(cmp.locator("[name=comparison] option")).to_have_count(2)
        await cmp.locator("[name=comparison]").select_option(B)
        rows=await cmp.locator("dl > div").all()
        def delta(i):return rows[i].locator("dd").last.locator("strong")
        await expect(delta(0)).to_have_text("-999,999,999,999,999,999,999,999,999,999")
        await expect(delta(1)).to_have_text("—")
        await expect(delta(3)).to_have_text("-93")
        await cmp.get_by_text("Exact honey-per-hour values").click()
        await expect(cmp.locator("details code").last).to_have_text("1.23456789012345")
        assert len(f.calls)==n
        assert await p.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        await hist.get_by_role("button",name="Next sessions").click()
        await asyncio.wait_for(f.started.wait(),3.0)
        await expect(cmp).to_have_count(0)
        await f.pick("Birch")
        if not await hist.count(): await p.get_by_role("button",name="Sessions",exact=True).click()
        await expect(hist.get_by_role("combobox").first).to_have_value(C)
        await cmp.get_by_role("button",name="Compare two sessions").click()
        f.wait.set()
        await expect(cmp.locator('[name=comparison] option')).to_have_count(2)
        assert not await cmp.locator(f'[value="{A}"],[value="{B}"],[value="{E}"]').count()
        await cmp.locator("[name=comparison]").select_option(D)
        await expect(cmp.locator(".compare-row dd strong").nth(2)).to_have_text("+3")
        await expect(hist.get_by_role("combobox").first).to_have_value(C)
        assert not f.unexpected and not f.errors,(f.unexpected,f.errors)
        await browser.close()
    print("PASS comparison: exact 30-digit negative delta, zero vs unknown/negative timing, exact server rate, 360px no overflow, no extra requests, reset during page/profile transition, late old page ignored")

if __name__=="__main__":
    asyncio.run(run(Path(sys.argv[1]).resolve()))
