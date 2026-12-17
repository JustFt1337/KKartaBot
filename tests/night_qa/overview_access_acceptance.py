"""Defensive W2 latest consent parser and semantic dashboard controls; synthetic Chromium."""
import asyncio,json,os,sys
from pathlib import Path
from playwright.async_api import async_playwright,expect
from live_acceptance import Fixture,prefs,latest

async def run(build):
  evidence=[]
  async with async_playwright() as pw:
    browser=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
    try:
        # Consent is never inferred from truthy wire values or a missing revision.
        for value in (None,{"rev":1,"stats":"false","bag":False},{"rev":1,"stats":1,"bag":False},
                      {"rev":1,"stats":True,"bag":"false"},{"stats":True,"bag":False},
                      {"rev":True,"stats":True,"bag":False},{"rev":-1,"stats":True,"bag":False}):
            f=Fixture(build);f.prefs=lambda _: (200,value)
            await f.open(browser);await f.pick("Amber")
            await expect(f.panel().get_by_role("status")).to_contain_text("No values are displayed")
            assert not any(path.endswith("/latest") for _,path,_,_ in f.apis)
            await expect(f.panel().locator("dd")).to_have_count(0)
            await f.close()
        evidence+=["seven-malformed-consent-forms-suppress-read"]

        # Guard malformed permission WHEN the server revision changes, not just at initial load.
        f=Fixture(build)
        pcount=0
        def recheck(pid):
            nonlocal pcount
            pcount+=1
            return 200,prefs() if pcount==1 else {"rev":2,"stats":"false","bag":False}
        f.prefs=recheck;f.latest=lambda pid:(200,latest(pid,val="72222222222222222222222",rev=2))
        await f.open(browser);await f.pick("Amber")
        await expect(f.panel().get_by_role("status")).to_contain_text("No values are displayed")
        assert pcount==2 and not await f.panel().locator("dd").count()
        await f.close()
        evidence+=["malformed-revision-recheck-discards-candidate-data"]

        for bad in ({"next_cursor":1},{"rows":[None]},{"rows":[{"pid":"pb","at":1}]}):
            f=Fixture(build);f.latest=lambda pid:(200,latest(pid)|bad)
            await f.open(browser);await f.pick("Amber")
            await expect(f.panel().get_by_role("status")).to_contain_text("No values are displayed")
            await expect(f.panel().locator("dd")).to_have_count(0)
            await f.close()
        evidence+=["latest-shape-rejects-overflow-null-and-foreign-rows"]

        f=Fixture(build);p=await f.open(browser,viewport={"width":360,"height":780})
        grid=p.get_by_role("button",name="Grid",exact=True);table=p.get_by_role("button",name="Table",exact=True)
        a=p.get_by_role("button",name="Amber",exact=True)
        await expect(a).to_have_accessible_description("Assigned No session data")
        await expect(grid).to_have_attribute("aria-pressed","true")
        await expect(table).to_have_attribute("aria-pressed","false")
        await table.focus();await table.press("Space")
        await expect(table).to_have_attribute("aria-pressed","true");await expect(grid).to_have_attribute("aria-pressed","false")
        await expect(a).to_have_accessible_description("Assigned")
        await expect(a).to_have_accessible_name("Amber")
        await a.focus();await a.press("Enter")
        group=p.get_by_role("group",name="Profile section")
        overview=group.get_by_role("button",name="Overview",exact=True)
        inventory=group.get_by_role("button",name="Inventory",exact=True)
        progress=group.get_by_role("button",name="Progress",exact=True)
        sessions=group.get_by_role("button",name="Sessions",exact=True)
        await expect(overview).to_have_attribute("aria-pressed","true")
        await expect(f.panel().get_by_text("Fresh observation",exact=True)).to_be_visible()
        await inventory.focus();await inventory.press("Enter")
        await expect(inventory).to_have_attribute("aria-pressed","true")
        for b in (overview,progress,sessions):await expect(b).to_have_attribute("aria-pressed","false")
        await expect(p.locator("[data-live=snapshots]")).to_be_visible()
        assert not await f.panel().count()
        await f.close()
        evidence+=["stable-card-name-and-described-by-target","kbd-grid-and-table-exclusive-state",
                   "kbd-labeled-profile-group-single-pressed","pressed-state-reflects-visible-panel"]
    finally:await browser.close()
  print(json.dumps({"checks":evidence},indent=2))

if __name__=="__main__":
    asyncio.run(run(Path(sys.argv[1]).resolve()))
