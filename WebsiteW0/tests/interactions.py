"""Complement screenshot sweeps with actual edits and keyboard interactions."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME') or None,args=['--no-sandbox'])
 for width in [320,412,1024]:
  p=b.new_page(viewport=dict(width=width,height=740),device_scale_factor=2 if width<768 else 1,is_mobile=width<768,has_touch=width<768)
  p.set_default_timeout(4000)
  errors=[]
  p.on('pageerror',lambda e:errors.append(str(e)))
  p.goto(Path('index.html').resolve().as_uri()+'#assets')
  assert p.evaluate('page==="home"')
  def go(k):
   p.evaluate('k=>location.hash=k',k)
   p.wait_for_function('k=>page===k',arg=k)
  def click(q):
   el=p.locator(q).first
   el.tap() if width<768 else el.click()
  def pick(i,n):
   p.locator('main .select').nth(i).click()
   click('#opt-'+str(n))
  click('.footer button')
  for el in p.locator('dialog summary').all():el.click()
  p.keyboard.press('Escape')
  go('login')
  for start,target in [('register','verify'),('verify','profiles'),('profiles','dash'),('recover','reset'),('reset','login'),('device','confirm'),('cancel','device'),('expired','device'),('confirm','profiles'),('login','profiles')]:
   go(start)
   if start=='profiles':pick(0,6)
   click('form .primary')
   p.wait_for_function('k=>page===k',arg=target)
  go('dash')
  click('[aria-label=Table]');pick(0,2);assert p.locator('.account').count()==1
  click('[aria-label=Grid]');pick(0,0);click('.account')
  pick(0,1);click('section .tabs button:nth-child(2)')
  p.locator('input[type=range]').press('ArrowLeft')
  go('settings')
  p.fill('[name=display]','ДлинноеИмяБезПробеловДляТеста')
  click('#profile .primary')
  click('.pickerbtn')
  for i in [3,1,2]:click(f'#avatar-tabs button:nth-child({i})')
  if p.evaluate('!!previewMedia["model:npc:Dapper Bear"]'):
   p.fill('#avatar-search','Dapper')
   click('[data-pick="npc:Dapper Bear"]');click('dialog .primary');p.reload()
   assert p.evaluate('avatar==="npc:Dapper Bear"')
  else:p.keyboard.press('Escape')
  click('main .tabs button:nth-child(2)')
  pick(0,1);pick(1,1);pick(2,1);click('.formbox input[type=checkbox]')
  click('main .tabs button:nth-child(5)')
  for i in range(4):pick(i,1)
  go('rank');pick(0,1);pick(1,1);p.fill('main input','deep');click('.player:not([hidden]) button')
  click('.heading button');go('rank');click('main .tabs button:nth-child(2)')
  assert p.locator('.player').count()==1
  click('.player button');click('.heading button');assert p.evaluate('favorites.size===0')
  go('builder')
  for key,i in [('1,1',0),('5,1',40),('1,10',9),('5,10',49),('3,5',24)]:
   click('[data-cell="C'+key+'"]')
   assert p.evaluate('beeSlot')==i
  click('[aria-label=Bee]')
  click('[data-filter=rarity]');click('[data-filter=color]')
  p.keyboard.press('Escape')
  p.locator('button[aria-label=Bee]').press('ArrowDown')
  p.fill('dialog input','Brave');p.keyboard.press('Enter')
  assert p.evaluate('bees[hive[24].type]')=='Brave'
  click('.gift-control')
  p.wait_for_function("document.querySelector('button[aria-label=Level]')!==null")
  click('[aria-label=Level]')
  p.mouse.click(1,1)
  assert not p.locator('dialog').is_visible()
  for i in range(1,12):
   pick(2,i);pick(3,0)
   assert p.evaluate('validImportedMutation(hive[24].mutation,hive[24].value)')
  pick(2,0)
  assert p.evaluate('!hive[24].mutation')
  click('.inspect a');p.wait_for_function('page==="advisor"')
  click('.inspect a');p.wait_for_function('page==="builder"')
  go('recipe');pick(0,0);click('.ingredient button');click('.ingredient button')
  click('summary');click('summary');click('.split section .wrap button')
  go('bond');click('.heading button');click('[aria-label=Remove]');click('.split section>button')
  assert not errors,errors
  print('Interaction checks passed',width,flush=True)
  p.close()
 b.close()
