"""Guest-only manual before/after comparison, with a working cross-tool transfer."""
import asyncio, sys
from pathlib import Path
from guest_bundle import run_guest

async def check(page,width,lang,theme,output):
    def tr(en,ru): return en if lang=="en" else ru
    dock=page.locator(".draft-compare")
    assert await dock.get_by_role("status").count()==0
    await dock.get_by_role("button",name=tr("Set current hive as baseline","Запомнить исходный улей")).click()
    assert "0 / 50" in await dock.get_by_role("status").inner_text()
    level=page.get_by_role("button",name="Level",exact=True)
    old=int((await level.inner_text()).strip()); new=old+1
    await level.click();await page.get_by_role("option",name=str(new),exact=True).click()
    await page.locator("#editor input[type=checkbox]").click()
    assert "1 / 50" in await dock.get_by_role("status").inner_text()
    await dock.locator("summary",has_text=tr("Slot details","По ячейкам")).click()
    assert f"{old} → {new}" in await dock.inner_text()
    if output:
        await dock.scroll_into_view_if_needed()
        await dock.screenshot(path=output / f"hive-compare-{width}-{lang}-{theme}.png")
    await dock.get_by_role("button",name=tr("Replace Bond planner groups","Заменить группы в Bond")).click()
    await page.wait_for_url("**/#bond")
    group=page.locator(".bond-group")
    await group.first.wait_for()
    assert await group.count()==1
    fields=group.locator("input")
    assert [await fields.nth(i).input_value() for i in range(4)]==[str(old),str(new),"1","0"]
    await page.evaluate("location.hash='builder'")
    await dock.wait_for()
    await dock.locator(".compare-manage summary").click()
    await dock.get_by_role("button",name=tr("Clear comparison","Очистить сравнение")).click()
    assert await dock.get_by_role("status").count()==0

if __name__=="__main__":
    asyncio.run(run_guest("builder",check,Path(sys.argv[1]) if len(sys.argv)>1 else None))
