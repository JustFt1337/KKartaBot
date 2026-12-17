"""Verify the manual W1 Hive Builder history; use the local release asset pack only."""
import asyncio, sys
from pathlib import Path
from guest_bundle import run_guest

async def check(page,width,lang,theme,output):
    def tr(en,ru): return en if lang=="en" else ru
    board=page.locator(".cell[data-cell]")
    undo=page.get_by_role("button",name=tr("Undo edit","Отменить правку"),exact=True)
    redo=page.get_by_role("button",name=tr("Redo edit","Вернуть правку"),exact=True)
    await board.first.wait_for()
    assert await board.count()==50 and await undo.is_disabled() and await redo.is_disabled()
    before=await board.first.get_attribute("aria-label")
    await page.locator("#editor input[type=checkbox]").click()
    after=await board.first.get_attribute("aria-label")
    assert before!=after and await undo.is_enabled()
    await board.nth(1).click()
    await undo.click()
    assert await board.first.get_attribute("aria-label")==before and await board.first.get_attribute("aria-pressed")=="true"
    await redo.click()
    assert await board.first.get_attribute("aria-label")==after
    await page.get_by_role("button",name=tr("Load demo","Загрузить демо"),exact=True).click()
    assert await board.first.get_attribute("aria-label")==before
    await undo.click()
    assert await board.first.get_attribute("aria-label")==after
    # Rejecting an item-removal confirmation is not an edit; accepting it is one atomic edit.
    equipped=page.locator(".cell").filter(has=page.locator(".gear")).first
    position=await equipped.get_attribute("data-cell")
    target=page.locator(f".cell[data-cell='{position}']")
    label=await target.get_attribute("aria-label")
    await target.click()
    async def remove_mutation():
        await page.get_by_role("button",name="Mutation",exact=True).click()
        await page.get_by_role("option").filter(has_text=tr("None","Нет")).first.click()
    await remove_mutation()
    await page.get_by_role("button",name=tr("Cancel","Отмена"),exact=True).click()
    assert await target.get_attribute("aria-label")==label and await redo.is_enabled()
    await remove_mutation()
    await page.get_by_role("button",name=tr("Unequip","Снять"),exact=True).click()
    assert await target.locator(".gear").count()==0 and await redo.is_disabled()
    await undo.click(); assert await target.get_attribute("aria-label")==label
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")

if __name__=="__main__":
    asyncio.run(run_guest("builder",check,Path(sys.argv[1]) if len(sys.argv)>1 else None))
