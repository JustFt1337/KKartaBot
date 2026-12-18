from playwright.sync_api import sync_playwright
from pathlib import Path
import sys, os
repo=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(exist_ok=True,parents=True)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('W1_BROWSER'),args=['--no-sandbox'])
 for width in [390]:
  p=b.new_page(viewport={'width':width,'height':900},color_scheme='dark')
  p.set_default_timeout(5000)
  def route(r):
   from urllib.parse import urlparse
   path=urlparse(r.request.url).path.strip('/')
   f=repo/'kk'/path if path.startswith('w1/') else repo/'kk/w1/index.html'
   if path=='kk/v1/csrf':r.fulfill(content_type='application/json',body='{"csrf":"local-fixture"}')
   elif path.startswith('kk/'):r.fulfill(status=401,content_type='application/json',body='{}')
   elif f.is_file():r.fulfill(path=f)
   else:r.abort()
  p.route('**/*',route)
  p.on('pageerror', lambda e: print('ERROR', str(e)))
  for page in ['progression']:
   if width==1920 and page!='progression':continue
   p.goto('http://localhost:18445/'+('stats' if page=='stats' else '#'+page))
   p.wait_for_timeout(850)
   p.locator('.strat-tabs button').first.wait_for(timeout=3500)
   assert 'Конфликт запасов' in p.locator('.strat').inner_text()
   if width==390:
    p.locator('.strat-itinerary button').filter(has_text='Petal Belt').click()
    p.get_by_role('button',name='Отметить достигнутой').click()
    p.get_by_role('button',name='Сохранить',exact=True).click()
    p.reload()
    p.locator('.strat-itinerary button').filter(has_text='Petal Belt').get_by_text('Достигнуто').wait_for()
    p.locator('.strat-tabs button').nth(2).click()
    assert 'Доступно' in p.locator('.strat-itinerary').inner_text()
    p.locator('.strat-tabs button').nth(1).click()
    p.locator('.strat-tabs button').nth(3).click()
    p.locator('.strat').locator('label').filter(has_text='Подходящий SSA получен').locator('select').select_option(label='Да')
    p.locator('.strat-tabs button').nth(1).click()
    p.locator('.strat-itinerary button').filter(has_text='Синий улей').get_by_text('Доступно').wait_for()
    print('PASS mobile click: belt completion unlocks quest; save/reload; SSA unlocks hive')
  p.close()
 b.close()
