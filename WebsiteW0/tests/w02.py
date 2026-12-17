"""Run from WebsiteW0. Optional W02_BASE is an external checkout of 78a741d/WebsiteW0."""
import os, json
from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path('proof')
out.mkdir(exist_ok=True)
issues=[]
audit="""() => {
 const problems=[], rect=x=>x.getBoundingClientRect();
 if(document.documentElement.scrollWidth>innerWidth) problems.push("width");
 for(const x of document.querySelectorAll('h1,h2,h3,button,a,input,img,dialog[open]')){
  const r=rect(x);
  if(x.matches('img') && r.width && !x.closest('.gear') && (r.width<14 || r.height<14 || r.width>innerWidth))problems.push('scale '+x.alt+' '+r.width+'x'+r.height);
  if(!r.width||!r.height||x.closest('.comb,.filters,.art,.client,.plot'))continue;
  const desc=x.tagName+' '+(x.textContent||x.alt||x.ariaLabel||'').trim().slice(0,22);
  if(r.left< -1||r.right>innerWidth+1)problems.push('bounds '+desc);
  if(x.scrollWidth>x.clientWidth+2 && x.matches('button,h1,h2,h3'))problems.push('clip '+desc);
  if(x.matches('button,a') && (r.height<24 || r.width<24))problems.push('target '+desc);
  if(x.matches('img')&&x.complete&&!x.naturalWidth)problems.push('image '+desc);
  if(x.matches('dialog')&&(r.bottom>innerHeight+1||r.top<0))problems.push('modal');
  if(x.matches('h1,h2,h3,button,a'))for(const y of x.parentNode.children){
   if(y===x||!y.matches('h1,h2,h3,button,a'))continue;
   const b=rect(y);
   if(Math.min(r.right,b.right)-Math.max(r.left,b.left)>2 && Math.min(r.bottom,b.bottom)-Math.max(r.top,b.top)>2)problems.push('overlap '+desc);
  }
 }
 return [...new Set(problems)]
}"""
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROME') or None,args=['--no-sandbox'])
 for width in [390,1440,320,360,412,768,1024,1920]:
  mobile=width<=768
  size=dict(width=width,height=844 if mobile else 1000)
  p=b.new_page(viewport=size,is_mobile=mobile,has_touch=mobile,device_scale_factor=2 if mobile else 1,
    **(dict(record_video_dir=str(out),record_video_size=size) if width==390 else {}))
  p.set_default_timeout(12000)
  p.on('pageerror',lambda e:issues.append(str(e)))
  p.on('requestfailed',lambda r:issues.append(r.url[:100]))
  def go(k):
   p.evaluate('k=>location.hash=k',k)
   p.wait_for_function('k=>page===k',arg=k)
  def shot(k):
   p.evaluate('document.fonts.ready')
   p.wait_for_timeout(330)
   p.screenshot(path=str(out/f'{width}-{k}.png'),full_page=not p.locator('dialog[open]').count(),scale='css')
   for issue in p.evaluate(audit):issues.append([width,k,issue])
  def click(q):
   p.locator(q).first.click()
   p.wait_for_timeout(180)
  def pick(q,i):
   click('[aria-label="'+q+'"]')
   click('#opt-'+str(i))
  if width in (390,1440) and os.getenv('W02_BASE'):
   p.goto((Path(os.environ['W02_BASE']).resolve()/'index.html').as_uri())
   for key in ['home','rank','builder','settings']:
    go(key)
    if key=='settings':click('.pickerbtn')
    p.screenshot(path=str(out/f'{width}-before-{key}.png'),full_page=key!='settings',scale='css')
  p.goto(Path('index.html').resolve().as_uri()+'#home')
  if width in [390,1440]:
   for k in ['home','product','login','dash','overview','rank','builder']:
    go(k);shot(k)
   p.locator('.comb').screenshot(path=str(out/f'{width}-cells.png'))
   click('[data-cell="C5,10"]')
   assert p.evaluate('beeSlot===49')
   click('[aria-label=Bee]');shot('bees')
   p.keyboard.press('Escape')
   click('[aria-label=Mutation]');shot('mutations')
   click('#opt-7');click('[aria-label=Value]');shot('values');click('#opt-1')
   click('[aria-label=Beequip]');shot('spicy')
   p.fill('dialog input','Bubble');shot('bubble');click('[role=option]')
   pick('Level',0);shot('conflict');click('#unequip')
   assert p.evaluate('!hive[49].equip && hive[49].level===1')
   pick('Level',19)
   if not p.evaluate('hive[49].gift'): click('.gift-control')
   for name in ['Brave','Windy']:
    pick('Bee',p.evaluate('bees.indexOf("'+name+'")'))
    click('[aria-label=Beequip]');shot(name);p.keyboard.press('Escape')
   go('settings');click('.pickerbtn');click('#avatar-tabs button:nth-child(2)');click('[data-pick=\"npc:Dapper Bear\"]');shot('avatar')
   p.keyboard.press('Escape')
   for route in ['settings','overview','rank']:
    go(route)
    for i in range(p.locator('main .tabs').first.locator('button').count()):
     p.locator('main .tabs').first.locator('button').nth(i).click();shot(route+str(i))
   go('home');click('.client');shot('client');p.keyboard.press('Escape')
   click('[aria-label=Design]');shot('design');p.keyboard.press('Escape')
   if mobile:
    click('[aria-label=Menu]');shot('menu');p.keyboard.press('Escape')
   go('product');click('section:nth-child(2) button:not([disabled])');shot('activation');p.keyboard.press('Escape')
   go('rank');click('.player button');click('.heading button');assert p.evaluate('favorites.size===1')
   shot('follow');go('recipe');pick('Recipe',2);shot('recipe');go('bond');click('.heading button');shot('bond')
   go('advisor');shot('advisor')
   for k in ['register','verify','recover','reset','profiles','device','confirm','cancel','expired']:
    go(k);p.screenshot(path=str(out/f'{width}-{k}.png'),scale='css')
   for i,style in enumerate(['Graphite','SoftGlass','Native']):
    p.evaluate('i=>{en=true;chooseStyle(i);chooseMode(1)}',i)
    go('builder');shot(style+'-light-en')
   p.evaluate('en=false;chooseStyle(2);chooseMode(0)')
  if width in (320,360,412,768,1024,1920):
   for k in ['home','rank','builder','settings','dash','recipe','bond']:
    go(k);p.screenshot(path=str(out/f'{width}-{k}.png'),scale='css')
  report=p.evaluate("""audit=>{
    let rows=[],n=0;
    for(const s of skinNames)for(const m of modeNames)for(const lang of [false,true]){
      skin=s;theme=m;en=lang;
      for(const k of Object.keys(titles).filter(k=>k!=='assets')){
        page=k;tab=0;render();n++;
        const errs=audit();
        if(errs.length)rows.push([k,s,m,lang,errs]);
      }
    }
    return {rows,n}
  }""".replace('audit=>{','()=>{const audit='+audit+';'))
  print(width,report['n'],len(report['rows']),str(report['rows'][:2])[:350],flush=True)
  issues+=report['rows']
  p.close()
 b.close()
(out/'issues.json').write_text(json.dumps(issues,ensure_ascii=False))
print('Issues',len(issues),str(issues[:6])[:400])
assert not issues
