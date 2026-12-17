import os
from playwright.sync_api import sync_playwright
from pathlib import Path
import os
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME',None),args=['--no-sandbox'])
 p=b.new_page(viewport=dict(width=390,height=844))
 p.set_default_timeout(2500)
 errors=[]
 p.on('pageerror',lambda e: errors.append(str(e)))
 p.on('request',lambda r: errors.append(r.url) if r.url.startswith('http') else None)
 p.goto(Path('index.html').resolve().as_uri())
 def go(k):
  p.evaluate("location.hash='"+k+"'")
  p.wait_for_function("page==='"+k+"'")
 def submit(k):
  p.locator('form button').click()
  p.wait_for_function("page==='"+k+"'")
 for k,d in [('login','profiles'),('register','verify'),('recover','reset'),('device','confirm')]:
  go(k)
  if k=='login':
   p.fill('input[type=email]','bad')
   p.locator('form button').click()
   assert not p.locator('form').evaluate('f=>f.checkValidity()')
   p.fill('input[type=email]','test@example.invalid')
  submit(d)
  if k=='device':submit('profiles')
 go('builder')
 p.locator('.comb button').nth(14).click()
 p.click('[aria-label=Bee]');p.click('#opt-0')
 assert p.evaluate('hive[14].type===0 and beeSlot===14'.replace(' and ',' && '))
 go('recipe')
 p.click('[aria-label=Recipe]');p.click('#opt-0')
 assert p.locator('details').count()
 p.locator('.ingredient > .line:first-child button').nth(1).click()
 assert not p.locator('details').count()
 go('bond')
 p.locator('.heading button').click()
 assert p.evaluate('groups.reduce((s,x)=>s+x[2],0)')==50
 go('settings')
 p.locator('.tabs button').last.click()
 assert p.locator('section .select').count()==4
 for w in [390,768,1440]:
  p.set_viewport_size(dict(width=w,height=844))
  for en in [0,1]:
   p.evaluate('en=!!'+str(en)+'; theme=en?"light":"dark";render()')
   for k in p.evaluate('Object.keys(titles).filter(k=>k!=="assets")'):
    go(k)
    if p.evaluate('document.body.scrollWidth>innerWidth'):errors.append([k,w,en])
 print('QA errors',errors)
 assert not errors
