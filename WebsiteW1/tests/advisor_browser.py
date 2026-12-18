"""Guest-only review of the declared blue model; no game or third-party requests."""
import asyncio, sys
from pathlib import Path
from guest_bundle import run_guest

async def check(page,width,lang,theme,output):
    # Read the same tab-local draft through the builder, then inspect its strategy breakdown.
    await page.evaluate("location.hash='builder'")
    await page.locator(".cell[data-cell]").first.wait_for()
    labels=await page.locator(".cell[data-cell]").evaluate_all("(els)=>els.map(e=>e.getAttribute('aria-label'))")
    await page.evaluate("location.hash='advisor'")
    await page.get_by_role("button",name="Blue",exact=True).click()
    details=page.locator(".advisor-rules")
    await details.wait_for()
    assert await details.get_attribute("open") is None
    assert len(labels)==50
    names=[s.split(" · ")[1].removesuffix(" Bee") for s in labels]
    await details.locator("summary").click()
    rules={"focus":(["Music"],["Looker","Commander"]),"melody":(["Music"],[]),"haste":([],["Hasty","Shocked","Ninja"]),"token-link":(["Music"],["Shocked","Exhausted"])}
    for key,(each,presence) in rules.items():
        row=details.locator(f"[data-rule='{key}']")
        total=sum(names.count(n) for n in each+presence)
        units=sum(names.count(n) for n in each)+sum(n in names for n in presence)
        assert int(await row.locator("[data-total=bees]").inner_text())==total
        assert int(await row.locator("[data-total=units]").inner_text())==units
        assert "d1b3c259c7de167bad56201cd920e35689f9513e" in await row.locator("a").get_attribute("href")
    if output:
        await details.scroll_into_view_if_needed()
        await details.screenshot(path=output / f"advisor-{width}-{lang}-{theme}.png")
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")

if __name__=="__main__":
    asyncio.run(run_guest("advisor",check,Path(sys.argv[1]) if len(sys.argv)>1 else None))
