"""Synthetic browser contracts for owner W2 export and erasure. No real data is downloaded or erased."""
import asyncio,json,os,sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.async_api import async_playwright,expect
from live_acceptance import Fixture,prefs
DUMMY="QA placeholder only"
class PrivacyFixture(Fixture):
    def __init__(self,dir):
        super().__init__(dir);self.ops=[];self.hold=None;self.enter=asyncio.Event()
        self.status=200;self.override=None
    async def route(self,route):
        req=route.request;path=urlparse(req.url).path
        if path not in ("/kk/v2/erase","/kk/v2/export"):return await super().route(route)
        data=req.post_data_json; op=path.split("/")[-1];assert req.method=="POST"
        self.ops.append((op,{k:v for k,v in data.items() if k!="password"}))
        assert data["password"]==DUMMY
        self.enter.set()
        if self.hold is not None:await self.hold.wait()
        body=self.override if self.override is not None else ({"rows":[{"pid":"pa","honey":"0"}],"rev":1,"next_cursor":None} if op=="export" else (prefs(rev=2)|dict(stats=False,bag=False)))
        try: return await route.fulfill(status=self.status,json=body)
        except Exception:
            if self.hold is not None:return
            raise
    async def manage(self,b,action):
        page=await self.open(b);await self.pick("Amber");scope=page.locator('[data-live="privacy"]')
        await scope.get_by_role("button",name="Manage data").click()
        await scope.get_by_role("button",name=("Export JSON" if action=="export" else "Prepare erasure…")).click()
        return scope
    async def prepare(self,scope):
        await scope.get_by_role("button",name="Verify selected profile").click()
        await scope.locator("[name=confirmation]").wait_for()
        assert not self.ops
        await scope.locator("[name=password]").fill(DUMMY)
        await scope.locator("[name=confirmation]").fill("ERASE pb")
        await scope.locator("[name=ack]").check()
        assert not await scope.locator("form button[type=submit]").is_enabled()
        await scope.locator("[name=confirmation]").fill("ERASE pa")
        await scope.locator("[name=ack]").uncheck()
        assert not await scope.locator("form button[type=submit]").is_enabled()
        await scope.locator("[name=ack]").check()
        await scope.locator("form button[type=submit]").click()
    async def finish(self):
        await self.ctx.close();assert not self.errors and not self.unexpected,(self.errors,self.unexpected)
async def run(build):
  passed=[]
  async with async_playwright() as pw:
    b=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
    try:
        # Local JSON represents one section and page, never the transient password or HTTP envelope.
        f=PrivacyFixture(build);scope=await f.manage(b,"export");assert not f.ops
        await scope.locator("[name=password]").fill(DUMMY);await scope.locator("button[type=submit]").click()
        a=scope.locator("a[download]");await a.wait_for()
        body=await a.evaluate("async a=>JSON.parse(await (await fetch(a.href)).text())")
        assert body["profile_id"]=="pa" and body["section"]=="latest" and body["rows"][0]["honey"]=="0"
        assert DUMMY not in json.dumps(body) and "password" not in body and "csrf" not in body
        assert await scope.locator("[name=password]").input_value()==""
        assert f.ops==[("export",{"pid":"pa","section":"latest","cursor":0,"limit":500})]
        await f.finish();passed+=["explicit-bounded-export","no-step-up-secret-in-json"]

        # While an export is in flight, select B; A's late response must not create B's download.
        f=PrivacyFixture(build);f.hold=asyncio.Event();scope=await f.manage(b,"export")
        await scope.locator("[name=password]").fill(DUMMY);await scope.locator("button[type=submit]").click()
        await asyncio.wait_for(f.enter.wait(),2);await f.pick("Birch");f.hold.set()
        await expect(f.page.get_by_role("heading",name="Birch",exact=True)).to_be_visible()
        await f.page.wait_for_timeout(120)
        assert not await f.page.locator("[data-live=privacy] a[download]").count()
        await f.finish();passed+=["late-export-does-not-follow-profile-switch"]

        # Mismatched profile in response -> no downloadable blob link.
        f=PrivacyFixture(build);f.override=dict(rows=[{"pid":"pb","honey":"17"}],rev=1,next_cursor=None)
        s=await f.manage(b,"export");await s.locator("[name=password]").fill(DUMMY)
        await s.locator("button[type=submit]").click();await expect(s.get_by_role("alert")).to_be_visible()
        assert not await s.locator("a[download]").count()
        await f.finish();passed+=["export-rejects-mismatched-profile"]
        # Malformed success is *uncertain*, not a confirmed deletion; verified fresh status and honest failure.
        for mode,code,reply,phrase in [
            ("uncertain",200,prefs(rev=2),"may have completed"),
            ("denied",403,{"error":"unauthorized"},"not accepted")
        ]:
            f=PrivacyFixture(build);f.status=code;f.override=reply
            s=await f.manage(b,"erase");await f.page.clock.install();await f.prepare(s)
            await expect(s.get_by_role("alert")).to_contain_text(phrase)
            await f.page.clock.fast_forward(180000)
            assert f.ops==[("erase",{"pid":"pa","rev":1})]
            assert not await s.locator("form [name=password]").count()
            assert "was erased" not in (await s.inner_text())
            await f.finish();passed.append(mode+"-never-confirms-erase")
        passed+=["typed-scope-and-ack-required","no-automatic-erase-replay"]
    finally:await b.close()
  print(json.dumps({"passed":len(passed),"checks":passed,"transport":"intercepted synthetic owner API only"},indent=2))
if __name__=="__main__":asyncio.run(run(Path(sys.argv[1]).resolve()))

