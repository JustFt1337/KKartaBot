"""Run after W1 build: python WebsiteW1/tests/bond_browser.py [screenshots]."""
import asyncio, sys
from pathlib import Path
from guest_bundle import run_guest

async def check(page,width,lang,theme,output):
    fields = page.locator("fieldset input")
    # 2 bees at level 2, each 35/40 toward level 3: 2 treats in total.
    for i, value in enumerate(["2", "3", "2", "35"]): await fields.nth(i).fill(value)
    summary = page.locator("section[aria-live]")
    assert await summary.locator("strong").all_text_contents() == ["10","2","2"]
    await page.get_by_label("Treat inventory" if lang=="en" else "Лакомства в запасе").fill("1")
    assert await summary.locator("strong").all_text_contents() == ["10","2","1"]
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), "horizontal overflow"
    if output: await page.screenshot(path=output / f"bond-{width}-{lang}-{theme}.png", full_page=True)
    await fields.nth(3).fill("40")  # Erroneous threshold: no old result remains.
    assert await summary.locator("strong").count() == 0
    assert ("threshold" if lang=="en" else "Укажите") in await summary.inner_text()
    await page.get_by_role("button", name="Use builder" if lang=="en" else "Из Hive Builder").click()
    assert await page.locator("fieldset").count() > 0
    for fieldset in await page.locator("fieldset").all():
        assert await fieldset.locator("input").nth(3).input_value()=="0"

if __name__ == "__main__":
    asyncio.run(run_guest("bond",check,Path(sys.argv[1]) if len(sys.argv)>1 else None))
