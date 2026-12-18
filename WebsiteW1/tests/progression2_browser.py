"""Chromium acceptance on the real compiled route with no external requests."""
from pathlib import Path
import asyncio,json,sys
from playwright.async_api import expect
from guest_bundle import run_guest

async def tab(page, name):
    await page.locator(".strat-tabs button").filter(has_text=name).click()

async def pick(page,title):
    mobile=page.locator(".strat-itinerary:visible button").filter(has_text=title)
    if await mobile.count():
        await mobile.first.click()
    else:
        await page.locator(".strategy-node").filter(has_text=title).first.click()

async def check(page,width,lang,theme,out):
    await expect(page.get_by_role("heading",name="Progression strategy")).to_be_visible()
    listing=".strat-itinerary:visible" if width<=720 else ".strat-stage"
    async def visible_status(title, status):
        row=page.locator(listing).locator("button" if width<=720 else ".strategy-node").filter(has_text=title).first
        await expect(row).to_contain_text(status)
    await visible_status("Petal Belt","Ready")
    await visible_status("Petal Wand","Stock conflict")
    await visible_status("Diamond Mask","Waiting")
    await visible_status("Cobalt Guard","Unknown")
    if out: await page.screenshot(path=out/f"equipment-{width}.png",full_page=True)

    await tab(page,"Quests")
    await visible_status("Tickle The Wind","Waiting")
    if out: await page.screenshot(path=out/f"quests-{width}.png",full_page=True)
    await tab(page,"Equipment")
    await pick(page,"Petal Belt")
    await page.get_by_role("button",name="Mark reached",exact=True).click()
    await tab(page,"Quests")
    await visible_status("Tickle The Wind","Ready")

    await tab(page,"Amulets")
    await expect(page.get_by_label("Suitable SSA obtained")).to_have_value("false")
    if out: await page.screenshot(path=out/f"amulets-{width}.png",full_page=True)
    await tab(page,"Hive evolution")
    await visible_status("Mixed hive · 10","Surpassed")
    await visible_status("Blue hive · 15","Waiting")
    if out: await page.screenshot(path=out/f"hives-{width}.png",full_page=True)
    await tab(page,"Amulets")
    await page.get_by_label("Suitable SSA obtained").select_option("true")
    await tab(page,"Hive evolution")
    await visible_status("Blue hive · 15","Ready")
    # Persist one complex plan, then import two valid Builder exports into separate target goals.
    await page.get_by_role("button",name="Save",exact=True).click()
    saved=await page.evaluate("JSON.parse(localStorage.getItem('kk.progression.studio/2'))")
    for title,level in (("Mixed hive · 14",14),("Blue hive · 15",15)):
        target=next(g["details"]["target"] for g in saved["plan"]["goals"] if g["title"]==title)
        raw=json.loads(target)
        assert len(raw["cells"])==50 and raw["cells"][0]["level"]==level
        await pick(page,title)
        await page.get_by_label("Import Builder target").set_input_files({
          "name":f"builder-target-{level}.json","mimeType":"application/json","buffer":target.encode()})
        await expect(page.locator(".strat-side").get_by_role("img",name="50 target hive cells")).to_be_visible()
        await page.get_by_role("button",name="Close",exact=True).click()
    await tab(page,"Resources")
    await expect(page.get_by_role("heading",name="Stock and reserves")).to_be_visible()
    if out: await page.screenshot(path=out/f"resources-{width}.png",full_page=True)
    await tab(page,"Equipment")
    await pick(page,"Petal Belt")
    await page.get_by_label("Prerequisite",exact=True).select_option("diamond-mask")
    await page.get_by_role("button",name="Add prerequisite",exact=True).click()
    await expect(page.locator(".strat-side")).to_contain_text("Cycle")
    await page.get_by_role("button",name="Save",exact=True).click()
    await page.reload()
    await visible_status("Petal Belt","Cycle")
    assert await page.evaluate("JSON.parse(localStorage.getItem('kk.progression.studio/2')).account.facts['milestone:supreme-star']") is True

out=Path(sys.argv[1]) if len(sys.argv)>1 else None
asyncio.run(run_guest("progression",check,out,[(w,"en","dark") for w in (390,768,1280,1440)],bootstraps=2))
