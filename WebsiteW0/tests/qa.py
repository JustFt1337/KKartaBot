import os
from playwright.sync_api import sync_playwright
from pathlib import Path
import sys
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME'),args=['--no-sandbox'])
 for width,height,key in [(390,844,'mobile'),(1440,900,'desktop')]:
  p=b.new_page(viewport=dict(width=width,height=height))
  p.set_default_timeout(2500)
  p.on('pageerror',lambda e: print(e))
  p.goto(Path('index.html').resolve().as_uri())
  def shot(name):
   p.evaluate('document.fonts.ready')
   if p.evaluate('document.body.scrollWidth>innerWidth'): print('overflow',key,name)
   p.screenshot(path=f'shots/{key}-{name}.png',animations='disabled')
  for skin in ['Graphite','Soft Glass','Native']:
   p.evaluate("skin='"+skin+"';render()")
   for k in ('home dash overview'+(' product login register settings rank player builder advisor recipe bond' if skin=='Native' else '')).split():
    p.evaluate("location.hash='"+k+"'")
    p.wait_for_function("page==='"+k+"'")
    shot(skin.replace(' ','')+'-'+k)
    if k=='settings':
     p.locator('.pickerbtn').click()
     shot('avatar')
     p.keyboard.press('Escape')
  p.close()
