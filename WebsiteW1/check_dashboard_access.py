"""Selected browser layout, semantics and contrast checks, not a full WCAG audit."""
from playwright.async_api import Error, expect

WIDTHS = (320,390,568,768,1024,1440,1920)

# Only opaque, uniform backgrounds may be measured this way. Do not silently score
# alpha overlays/gradients or use CSS token definitions in place of rendered styles.
RATIO = """el=>{
  const channels=s=>(s.match(/[.\\d]+/g)||[]).map(Number);
  const lum=v=>v.slice(0,3).map(a=>a/255).map(a=>a<=.04045?a/12.92:((a+.055)/1.055)**2.4)
    .reduce((n,a,i)=>n+a*[.2126,.7152,.0722][i],0);
  const c=channels(getComputedStyle(el).color);
  if(c.length!==3)throw Error('nonopaque foreground');
  let bg;
  for(let n=el;n;n=n.parentElement) {
    const s=getComputedStyle(n),v=channels(s.backgroundColor);
    if(s.backgroundImage!=='none'||Number(s.opacity)!==1)throw Error('complex background');
    if(v.length===3 || v[3]===1){bg=v;break;}
    if(v[3]!==0)throw Error('blended background');
  }
  if(!bg)throw Error('missing background');
  const a=lum(c),b=lum(bg);return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
}"""

async def audit_panel(page, panel, text_selectors, name):
    body=page.locator("body")
    initial=await body.get_attribute("data-theme")
    assert initial == "dark", (name, initial)
    themes = ["dark"]
    prior=page.viewport_size
    try:
        for theme in themes:
            # Exercise the actual existing theme stylesheet without saving owner settings.
            await body.evaluate("(el,value)=>el.dataset.theme=value",theme)
            for width in WIDTHS:
                await page.set_viewport_size({"width":width,"height":864})
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), (name,theme,width,"document overflow")
                assert await panel.evaluate("e=> e.scrollWidth<=e.clientWidth+1"),(name,theme,width,"panel overflow")
            # Theme changes can start an inherited W1 card color transition; measure
            # the settled skin, not an arbitrary frame interpolated between themes.
            await panel.evaluate("""async el=>{
              void el.offsetWidth;
              await Promise.all(el.getAnimations({subtree:true}).filter(a=>
                a.effect && a.effect.getComputedTiming().endTime<=2000).map(a=>a.finished.catch(()=>{})));
            }""")
            ratios={}
            for selector in text_selectors:
                el=panel.locator(selector).first
                assert await el.is_visible(),(name,selector)
                try:
                    ratios[selector]=round(await el.evaluate(RATIO),2)
                except Error as e:
                    if "complex background" not in str(e):
                        raise
                    print("W2 manual contrast check required (gradient):",name,selector,flush=True)
                    continue
                assert ratios[selector]>=4.5,(name,theme,selector,ratios[selector])
            print("W2 UI sample:",name,theme,"7 widths, text contrast",ratios,flush=True)
    finally:
        await body.evaluate("(el,value)=>el.dataset.theme=value",initial)
        if prior: await page.set_viewport_size(prior)

async def assert_focus(locator):
    await expect(locator).to_be_focused()
    assert await locator.evaluate("""e=> e.matches(':focus-visible') && parseFloat(getComputedStyle(e).outlineWidth)>=2
     && getComputedStyle(e).outlineStyle!=='none'""")
