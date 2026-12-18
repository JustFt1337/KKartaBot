"""Run from repo root after npm run build; synthetic localhost guest, Chromium only."""
from pathlib import Path
import os,json,sys
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
repo=Path.cwd();out=Path(sys.argv[1]) if len(sys.argv)>1 else repo/'docs/visual-recovery/studio'
out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('W1_BROWSER','/usr/bin/chromium'),args=['--no-sandbox'])
 for width in [390,768,1280,1440,1920]:
  p=b.new_page(viewport={'width':width,'height':900},color_scheme='dark',has_touch=(width==390))
  def route(r):
   path=urlparse(r.request.url)
   if path.hostname!='localhost':r.abort();return
   if path.path=='/kk/v1/csrf':r.fulfill(json={'csrf':'local-fixture'})
   elif path.path.startswith('/kk/'):r.fulfill(status=401,json={})
   else:
    file=repo/'kk'/path.path.lstrip('/') if path.path.startswith('/w1/') else repo/'kk/w1/index.html'
    r.fulfill(path=file)
  p.route('**/*',route);p.goto('http://localhost:18445/#progression')
  p.locator('.sg-card').first.wait_for();p.wait_for_timeout(450)
  assert p.locator('.sg-card').count()==4
  assert p.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
  p.screenshot(path=out/f'canvas-{width}.png',full_page=True)
  if width==390:
   zoom=p.locator('.react-flow__viewport').get_attribute('style');p.locator('.react-flow__controls-zoomin').tap();p.wait_for_timeout(350);assert zoom!=p.locator('.react-flow__viewport').get_attribute('style')
   pane=p.locator('.react-flow__pane').bounding_box();cdp=p.context.new_cdp_session(p);x=pane['x']+45;y=pane['y']+50
   prev=p.locator('.react-flow__viewport').get_attribute('style')
   for k,dx in [('touchStart',0),('touchMove',20),('touchMove',55),('touchEnd',55)]:
    cdp.send('Input.dispatchTouchEvent',{'type':k,'touchPoints':[] if k=='touchEnd' else [{'x':x+dx,'y':y+dx}]})
   p.wait_for_timeout(120);assert prev!=p.locator('.react-flow__viewport').get_attribute('style')
   p.locator('.react-flow__controls-fitview').tap();p.wait_for_timeout(350);p.locator('.sg-card').first.tap();assert p.locator('.sg-inspector').is_visible();p.locator('.sg-inspector-title button').tap()
   p.locator('.sg-tools .sg-mobile').tap();p.screenshot(path=out/'inspector-390.png',full_page=True);p.locator('.sg-inspector-title button').click()
  p.locator('.sg-tools button').filter(has_text='＋').click();assert p.locator('.sg-card').count()==5
  p.locator('.sg-tools button[aria-label=Undo]').click();assert p.locator('.sg-card').count()==4
  p.locator('.sg-tools button[aria-label=Redo]').click();assert p.locator('.sg-card').count()==5
  p.locator('.sg-head button').click();assert len(p.evaluate("JSON.parse(localStorage.getItem('kk.studio.slot.0')).nodes"))==5
  p.reload();p.locator('.sg footer button').first.click();assert p.locator('.sg-card').count()==5
  p.close()
 b.close()
