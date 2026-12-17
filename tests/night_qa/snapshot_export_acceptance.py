"""Snapshot export must use the v2 normalized object contract, synthetic browser fixture."""
import asyncio,json,os,sys
from pathlib import Path
from playwright.async_api import async_playwright,expect
from privacy_acceptance import PrivacyFixture,DUMMY

async def run(build):
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
        cases=[({"1":0,"999999":2147483647},True),({},True),('{"1":0}',False),
               ({"01":0},False),({"1":2147483648},False),({"1":True},False),
               ({str(i+1):0 for i in range(129)},False)]
        for items,ok in cases:
            f=PrivacyFixture(build)
            f.override={"rows":[{"pid":"pa","sid":"a"*32,"kind":"inventory","at":1797537600,"expires":1797538600,"items":items}],
                        "rev":1,"next_cursor":None}
            scope=await f.manage(browser,"export")
            await scope.locator("[name=section]").select_option("snapshots")
            await scope.locator("[name=password]").fill(DUMMY)
            await scope.locator("button[type=submit]").click()
            file=scope.locator("a[download]")
            if ok:
                await file.wait_for()
                body=await file.evaluate("async a=>JSON.parse(await (await fetch(a.href)).text())")
                assert body["section"]=="snapshots" and body["profile_id"]=="pa"
                assert body["rows"][0]["items"]==items
                assert DUMMY not in json.dumps(body)
            else:
                await expect(scope.get_by_role("alert")).to_be_visible()
                await expect(file).to_have_count(0)
            assert f.ops==[("export",{"pid":"pa","section":"snapshots","cursor":0,"limit":500})]
            await f.finish()
        await browser.close()
    print("PASS snapshot JSON contract (7): normalized map, empty, zero, signed32 max, raw SQLite string rejection, invalid ID/count/size")

if __name__=="__main__":
    asyncio.run(run(Path(sys.argv[1]).resolve()))
