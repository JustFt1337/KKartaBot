"""Run after W1 build: python WebsiteW1/tests/craft_browser.py [screenshots]."""
import asyncio, sys
from pathlib import Path
from guest_bundle import run_guest

async def check(page,width,lang,theme,output):
    goals = page.locator(".craft-goal")
    result = page.locator("section[aria-live]")
    await result.locator(".cr-blueprint").wait_for()
    def row(item): return result.locator(f"[data-resource='{item}']")
    def text(en,ru): return en if lang=="en" else ru
    # 1 Glue requires 50 Gumdrops at five minutes plus one Glue batch.
    assert "4" in await result.locator("strong").inner_text() and "15" in await result.locator("strong").inner_text()
    await result.locator(".cr-ledger>summary").click()
    await goals.nth(0).locator("input").fill("2")
    await page.get_by_role("button", name=text("Add goal","Добавить цель")).click()
    await goals.nth(1).locator("button[aria-haspopup=dialog]").click()
    await page.get_by_role("option").filter(has_text="Gumdrops").click()
    await goals.nth(1).locator("input").fill("20")
    details=page.locator(".craft-supplies")
    await details.locator("summary").click()
    for item,q in [("Glue",1),("Gumdrops",10),("Blueberry",8)]:
        await page.get_by_label(text("On hand","В наличии")+" · "+item,exact=True).fill(str(q))
    await page.get_by_label(text("Queued output","Ожидается из очереди")+" · Gumdrops",exact=True).fill("5")
    await details.locator("summary").click()
    assert await row("Gumdrops").locator("dd").all_text_contents() == ["70","10","5","55"]
    assert await row("Blueberry").locator("dd").all_text_contents() == ["165","8","157"]
    assert await result.locator("strong").inner_text()==text("4 h 40 min","4 ч 40 мин")
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    await page.evaluate("window.scrollTo(0,0); document.activeElement?.blur()")
    if output: await page.screenshot(path=output / f"craft-{width}-{lang}-{theme}.png", full_page=True)
    await row("Gumdrops").get_by_role("button").click()
    assert await row("Gumdrops").locator("dd").all_text_contents()==["70","10","5","55"]
    assert await row("Blueberry").count()==0
    assert await result.locator("strong").inner_text()==text("0 h 5 min","0 ч 5 мин")
    await goals.nth(1).locator("input").fill("0")
    assert await result.locator(".craft-line").count()==0
    assert text("per goal","целые цели") in await result.inner_text()

if __name__=="__main__":
    asyncio.run(run_guest("recipe",check,Path(sys.argv[1]) if len(sys.argv)>1 else None))
