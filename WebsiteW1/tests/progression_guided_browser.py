"""Additional offline form checks; reuses mounted local guest-only guard."""
import asyncio,json,sys
from pathlib import Path
from progression_route_browser import run

async def verify_guided(page, panel, lang, theme, width, evidence):
    def tr(ru,en): return ru if lang=="ru" else en
    edit=panel.locator("#kp-form-toggle");source=panel.locator("#kp-plan")
    apply=panel.get_by_role("button",name=tr("Применить к черновику","Apply to draft"))
    base=await source.input_value();await edit.click()
    await panel.locator("#kp-select-goal").select_option("prep")
    await panel.get_by_role("checkbox",name=tr("Проверить итог","Review the result"),exact=False).check()
    await apply.click();assert "cycle" in await panel.get_by_role("alert").inner_text()
    assert await source.input_value()==base
    await panel.get_by_role("checkbox",name=tr("Проверить итог","Review the result"),exact=False).uncheck()
    assert not await panel.get_by_role("alert").count()
    await panel.locator("#kp-cost-resource").select_option("ticket")
    assert await panel.locator("#kp-cost-amount").input_value()=="5"
    await panel.locator("#kp-cost-amount").fill("0")
    if evidence: await page.screenshot(path=evidence/f"guided-{width}-{lang}-{theme}.png",full_page=True)
    await apply.click()
    assert await edit.get_attribute("aria-expanded")=="false"
    doc=json.loads(await source.input_value())
    assert doc["goals"][0]["spend"]["ticket"]=="0" and doc["goals"][1]["spend"]["glue"] is None
    assert tr("Не хватает: 0","Shortage: 0") in await panel.locator(".kp-budget>div").first.inner_text()
    await source.fill("{}");await edit.click()
    assert await panel.get_by_role("alert").count()==1 and not await panel.locator("#kp-goal-id").count()
    assert await source.input_value()=="{}"
    await source.fill("");await edit.click()
    await panel.locator("#kp-goal-id").fill("first-goal")
    await panel.locator("#kp-goal-title").fill(tr("Первый шаг","First step"))
    await apply.click();assert json.loads(await source.input_value())["targets"]==["first-goal"]
    await edit.click();await panel.locator("#kp-goal-id").fill("second_goal")
    await panel.locator("#kp-goal-title").fill(tr("Второй шаг","Second step"))
    await panel.get_by_role("checkbox",name=tr("Первый шаг","First step"),exact=False).check()
    await apply.click()
    assert json.loads(await source.input_value())["goals"][1]["after"]==["first-goal"]
    assert tr("Ожидает предшественников","Waiting for prerequisites") in await panel.locator(".kp-goals li").nth(1).inner_text()
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    print(f"PASS guided {width}px {lang} {theme}: fail-closed invalid source/cycle, exact zero, blank add, prereq edit")
if __name__=="__main__":asyncio.run(run(sys.argv[1],Path(sys.argv[2]) if len(sys.argv)>2 else None,verify_guided))
