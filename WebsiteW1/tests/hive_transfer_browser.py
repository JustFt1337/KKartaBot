"""User-initiated offline JSON export + preview/confirm; actual Chromium download and file input."""
import asyncio, json, sys
from pathlib import Path
from guest_bundle import run_guest

async def check(page,width,lang,theme,output):
    def tr(en,ru): return en if lang=="en" else ru
    dock=page.locator(".draft-transfer");await dock.wait_for()
    cells=page.locator(".cell[data-cell]")
    start=await cells.first.get_attribute("aria-label")
    async with page.expect_download() as e: await dock.get_by_role("button",name=tr("Download draft JSON","Скачать черновик JSON")).click()
    download=await e.value;assert download.suggested_filename=="karta-manual-hive.json"
    payload=json.loads(Path(await download.path()).read_text())
    assert set(payload)=={"schema","species","cells"} and len(payload["cells"])==50
    assert all(set(c)=={"type","level","gift","mutation","value","equip"} for c in payload["cells"])
    await dock.locator("summary").click()
    file=dock.locator("input[type=file]");textarea=dock.locator("textarea")
    async def put(v): await file.set_input_files(dict(name="manual.json",mimeType="application/json",buffer=json.dumps(v).encode()))
    await put(payload)
    apply=dock.get_by_role("button",name=tr("Apply as one edit","Применить как одну правку"),exact=True)
    await apply.wait_for();assert await apply.is_disabled()
    payload["cells"][0]["gift"]=not payload["cells"][0]["gift"]
    await textarea.fill(json.dumps(payload));await dock.get_by_role("button",name=tr("Validate and compare","Проверить и сравнить")).click()
    assert await apply.is_enabled() and await cells.first.get_attribute("aria-label")==start
    # Change current draft by another edit; old preview cannot overwrite it.
    await cells.nth(1).click();await page.locator("#editor input[type=checkbox]").click()
    assert await apply.count()==0 and tr("changed","изменился") in await dock.inner_text()
    undo=page.get_by_role("button",name=tr("Undo edit","Отменить правку"),exact=True)
    await undo.click();await dock.get_by_role("button",name=tr("Validate and compare","Проверить и сравнить")).click()
    if output: await dock.screenshot(path=output / f"hive-transfer-{width}-{lang}-{theme}.png")
    await apply.click();assert await cells.first.get_attribute("aria-label")!=start
    await undo.click();assert await cells.first.get_attribute("aria-label")==start
    bad={**payload,"unrecognized":"do-not-echo"};await put(bad)
    await dock.get_by_role("alert").wait_for();assert await textarea.input_value()==""
    assert await cells.first.get_attribute("aria-label")==start and await apply.count()==0
    if output: await dock.screenshot(path=output / f'hive-transfer-error-{width}-{lang}-{theme}.png')
    await file.set_input_files(dict(name="too-big.json",mimeType="application/json",buffer=b" "*32769))
    assert "32" in await dock.get_by_role("alert").inner_text()
    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")

if __name__=="__main__":
    asyncio.run(run_guest("builder",check,Path(sys.argv[1]) if len(sys.argv)>1 else None))
