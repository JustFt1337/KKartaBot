import os
from playwright.sync_api import sync_playwright
from pathlib import Path
import os
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME',None),args=['--no-sandbox'])
 size={'width':390,'height':844}
 p=b.new_page(viewport=size,record_video_dir='recording',record_video_size=size)
 p.set_default_timeout(3500)
 errors=[]
 p.on('pageerror',lambda e: errors.append(str(e)))
 p.on('request',lambda r: errors.append(r.url) if r.url.startswith('http') else None)
 p.goto(Path('index.html').resolve().as_uri())
 def pause(n=850):p.wait_for_timeout(n)
 def click(sel,n=850):
  p.locator(sel).first.click()
  pause(n)
 def snap(key,selector='body'):
  p.locator(selector).first.screenshot(path='shots/'+key+'.png')
 pause(1300)
 click('.pitch a.secondary',1300)
 click('[aria-label=Table]')
 snap('table','.rows')
 click('[aria-label=Grid]',400)
 p.select_option('.toolbar select','2');pause()
 assert p.locator('.account').count()==1
 p.select_option('.toolbar select','0');pause(350)
 snap('card','.account')
 click('.account')
 p.locator('input[type=range]').press('Home')
 for i in range(55):p.keyboard.press('ArrowRight');pause(14)
 snap('chart','section')
 click('.tabs button:nth-child(2)')
 click('[aria-label=Menu]')
 snap('menu','dialog')
 click('dialog a[href="#settings"]')
 click('.pickerbtn')
 snap('picker','dialog')
 click('[aria-label="Cub 7"]')
 p.fill('input[name=display]','Mira')
 click('#profile button')
 assert p.locator('.formbox h2').inner_text()=='Mira'
 click('[aria-label=Menu]',450)
 click('dialog a[href="#rank"]')
 p.fill('input[type=search]','Dusk')
 assert p.locator('.player:visible').count()==1
 pause(650)
 click('.player:visible button:last-child')
 click('.player:visible button:first-child')
 click('[aria-label=Menu]',400)
 click('dialog a[href="#builder"]')
 click('.comb button:nth-child(15)',440)
 p.select_option('[aria-label=Bee]','0')
 p.locator('section select').first.scroll_into_view_if_needed()
 pause()
 click('section a.primary')
 click('[aria-label=Design]')
 snap('design','dialog')
 click('dialog button:text-is("Soft Glass")')
 click('dialog button:text-is("Graphite")')
 click('dialog button:text-is("Karta Native")')
 p.keyboard.press('Escape')
 pause(500)
 vid=p.video
 p.close()
 print(vid.path(),errors)
 assert not errors
 b.close()
