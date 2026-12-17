"""One-quote planning from user-provided synthetic amounts; isolated guest route only."""
import asyncio, sys
from pathlib import Path
from guest_bundle import run_guest

async def check(page,width,lang,theme,output):
    def tr(en,ru): return en if lang=='en' else ru
    panel=page.locator('.ticket-planner');await panel.locator('summary').click()
    status=panel.locator('.ticket-result');assert tr('unknown','неизвестно') in await status.inner_text()
    if output: await panel.screenshot(path=output / f'ticket-empty-{width}-{lang}-{theme}.png')
    base=[(tr('Tickets on hand','Билетов в наличии'),'85'),(tr('Tickets to spend on goal','Билетов на цель'),'100'),
          (tr('Ticket reserve to keep','Неприкосновенный остаток билетов'),'20'),(tr('Honey budget','Бюджет мёда'),'360')]
    for k,v in base: await panel.get_by_label(k,exact=True).fill(v)
    for i,(tickets,cost) in enumerate([(10,100),(40,340),(50,450)],1):
        if i>1: await panel.get_by_role('button',name=tr('Add quote','Добавить предложение')).click()
        await panel.get_by_label(tr('Tickets offered ','Билетов в предложении ')+str(i),exact=True).fill(str(tickets))
        await panel.get_by_label(tr('Total Honey price ','Полная цена в мёде ')+str(i),exact=True).fill(str(cost))
    assert tr('Quote 2','Предложение 2') in await status.locator('h3').inner_text()
    assert '5' in await status.locator('[data-quote-result="2"]').inner_text() and '20' in await status.locator('[data-quote-result="2"]').inner_text()
    if output: await status.screenshot(path=output / f'ticket-{width}-{lang}-{theme}.png')
    await panel.get_by_label(base[-1][0],exact=True).fill('320');assert tr('partial','частично') in await status.locator('h3').inner_text()
    await panel.get_by_label(base[-1][0],exact=True).fill('0');assert tr('No quote','Нет предложения') in await status.locator('h3').inner_text()
    await panel.get_by_label(base[0][0],exact=True).fill('120');assert tr('without','без покупки') in await status.locator('h3').inner_text()
    await panel.get_by_label(base[0][0],exact=True).fill('');assert tr('unknown','неизвестно') in await status.inner_text()
    assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')

if __name__=='__main__': asyncio.run(run_guest('recipe',check,Path(sys.argv[1]) if len(sys.argv)>1 else None))
