"""One continuous phone recording. Do not mix full-page screenshot resizes into the video."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME') or None,args=['--no-sandbox'])
 size={'width':390,'height':844}
 p=b.new_page(viewport=size,device_scale_factor=2,is_mobile=True,has_touch=True,
              record_video_dir='proof',record_video_size=size)
 p.set_default_timeout(5000)
 p.goto(Path('index.html').resolve().as_uri())
 def tap(q,ms=730):
  p.locator(q).first.tap()
  p.wait_for_timeout(ms)
 def menu(k):
  tap('[aria-label=Menu]',470)
  tap('dialog a[href="#'+k+'"]',1150)
 def scroll(y):
  p.evaluate("y=>window.scrollBy({top:y,behavior:'smooth'})",y)
  p.wait_for_timeout(920)
 p.wait_for_timeout(1000)
 scroll(400)
 tap('.tile[href="#rank"]')
 tap('.player button')
 tap('.heading button')
 menu('builder')
 scroll(150)
 tap('[data-cell="C5,10"]')
 tap('button[aria-label=Bee]')
 p.fill('dialog input','Spicy')
 p.wait_for_timeout(640)
 tap('[role=option]')
 tap('button[aria-label=Mutation]',1100)
 tap('#opt-7')
 tap('button[aria-label=Value]')
 tap('#opt-4')
 tap('button[aria-label=Beequip]',1050)
 p.fill('dialog input','Bubble')
 p.wait_for_timeout(850)
 tap('[role=option]',900)
 scroll(-770)
 menu('settings')
 tap('.pickerbtn')
 tap('#avatar-tabs button:nth-child(2)')
 tap('[data-pick="npc:Dapper Bear"]',1100)
 tap('dialog button.primary',1000)
 tap('[aria-label=Design]')
 tap('.theme-choice:nth-child(2)')
 tap('dialog .wrap button:nth-child(2)')
 tap('dialog .close')
 menu('builder')
 scroll(125)
 video=p.video
 p.close()
 video.save_as('proof/phone.webm')
 if video.path()!=Path('proof/phone.webm').resolve():video.delete()
 b.close()
