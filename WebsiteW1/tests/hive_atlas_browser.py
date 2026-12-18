import asyncio, sys
from pathlib import Path
from guest_bundle import run_guest
from hive_compare_browser import check as compare
out=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[2]/"docs/VisualRecovery/hive"
async def advisor(p,w,l,t,o):
    await p.get_by_role('heading',name="Hive Advisor").wait_for()
    await p.screenshot(path=o/f"advisor-{w}.png",full_page=True)
    for s in ["Blue","Red","White","Mixed"]:
        btn=p.get_by_role("button",name=s,exact=True);await btn.click()
        assert await btn.get_attribute("aria-pressed")=="true"
async def compare_workspace(p,w,l,t,o):
    await p.get_by_role("button",name="Сравнение",exact=True).click()
    scope=p.locator(".draft-compare")
    await scope.get_by_role("button",name="Запомнить исходный улей").click()
    await p.get_by_role("button",name="Править желаемый улей").click()
    await p.locator("#editor input[type=checkbox]").click()
    await p.get_by_role("button",name="Сравнение",exact=True).click()
    assert "1 / 50" in await scope.get_by_role("status").inner_text()
    if w==390:
        await scope.get_by_role("button",name="Желаемый",exact=True).click()
    await scope.locator("figure:visible select").last.select_option("0")
    assert await scope.locator(".atlas-slot-note:visible").count()==1
    await p.screenshot(path=o/f"compare-page-{w}.png",full_page=True)

async def main():
    cases=[(w,"ru","dark") for w in (390,768,1280,1440)]
    await run_guest("advisor",advisor,out,cases)
    await run_guest("builder",compare,out,cases)
    await run_guest("builder",compare_workspace,out,cases)
asyncio.run(main())
