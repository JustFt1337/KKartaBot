import os
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(os.environ.get('W01_ROOT',Path(__file__).resolve().parents[1])).resolve()
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.getenv('CHROME') or None,args=['--no-sandbox'])
    size={'width':390,'height':844}
    p=b.new_page(viewport=size,record_video_dir='film',record_video_size=size)
    p.set_default_timeout(4000)
    errors=[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.on('requestfailed',lambda r: errors.append(r.url[:120]))
    p.goto((root/'index.html').as_uri()+'#dash')
    def click(selector,wait=740):
        p.locator(selector).first.click()
        p.wait_for_timeout(wait)
    def menu(page):
        click('[aria-label=Menu]',370)
        click('dialog a[href="#'+page+'"]',950)
    p.wait_for_timeout(1200)
    click('[aria-label=Design]')
    click('.theme-choice:nth-child(2)')
    click('dialog .wrap button:nth-child(2)')
    click('dialog .wrap button:nth-child(1)',380)
    click('.theme-choice:nth-child(3)',420)
    click('dialog .close')
    click('.account')
    p.mouse.wheel(0,480)
    p.wait_for_timeout(850)
    p.mouse.wheel(0,-510)
    p.wait_for_timeout(500)
    click('.tabs button:nth-child(2)')
    click('.tabs button:nth-child(3)')
    menu('builder')
    p.select_option('[aria-label="Hive Skin"]','2')
    click('.comb button:nth-child(13)')
    p.mouse.wheel(0,550)
    p.wait_for_timeout(700)
    p.select_option('[aria-label=Bee]',label="Tabby")
    p.wait_for_timeout(740)
    click('.inspect a')
    menu('settings')
    click('.pickerbtn')
    if p.evaluate('inReview'):
        click('#avatar-tabs button:nth-child(2)')
        click('#avatar-tabs button:nth-child(3)')
        p.fill('#avatar-search','Tabby')
        click('[data-pick="bee3d:Tabby Bee"]')
    click('dialog button.primary')
    menu('assets')
    for cat in ['Bee Portraits','Stickers','Amulets','Collectors']:
        p.select_option('#asset-category',cat)
        p.wait_for_timeout(800)
    click('.asset-tile',1250)
    vid=p.video
    p.close()
    print(vid.path(),errors)
    assert not errors
    b.close()
