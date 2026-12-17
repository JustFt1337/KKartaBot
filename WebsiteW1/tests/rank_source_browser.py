"""Both direct W1 routes must fail closed without an approved upstream.
Run after W1 build: python WebsiteW1/tests/rank_source_browser.py [shots].
"""
import asyncio
import sys
from pathlib import Path
from guest_bundle import run_guest


async def run(output=None):
    for route in ("rank", "player"):
        async def check(page, width, lang, theme, output):
            body = page.locator("section[data-state='no-public-source']")
            await body.wait_for()
            en = lang == "en"
            assert (await body.get_by_role("heading", level=2).inner_text()) == (
                "No verified public source" if en else "Нет подтверждённого источника")
            assert await body.locator("dd").all_text_contents() == (
                ["Unknown", "No verified snapshot"] if en else ["Неизвестен", "Нет подтверждённого снимка"])
            assert not await page.locator(".player, .plot, [type=search], [type=range]").count()
            assert await body.locator("a[href='/#tools']").count() == 1
            if route == "player":
                back = page.locator("a[href='/#rank']").filter(has_text="←")
                await back.wait_for()
            if output:
                await page.screenshot(path=output / f"w4-{route}-{width}-{lang}-{theme}.png", full_page=True)
            if route == "player":
                await back.click()
                await page.get_by_role("heading", level=1, name="Leaderboards" if en else "Рейтинги").wait_for()
                assert await body.count() == 1
            await body.locator("a[href='/#tools']").click()
            card = page.locator("a.tile[href='/#rank']")
            assert await card.locator("p").inner_text() == (
                "No ranking source connected" if en else "Источник рейтингов не подключён")
        await run_guest(route, check, output)


if __name__ == "__main__":
    asyncio.run(run(Path(sys.argv[1]) if len(sys.argv) > 1 else None))
