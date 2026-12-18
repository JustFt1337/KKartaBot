from pathlib import Path
import sys, asyncio
from guest_bundle import run_guest
async def check(p,w,l,t,o):
 await p.locator('.cr-tree').first.wait_for()
 await p.locator(".cr-stepper button").last.click()
 assert await p.locator(".cr-stepper output").inner_text()=="2"
 await p.locator(".cr-stepper button").first.click()
 assert await p.locator(".cr-stepper output").inner_text()=="1"
 assert await p.locator(".cr-stepper output").evaluate("el => getComputedStyle(el).position !== 'fixed'")
 pos=await p.locator(".cr-stepper output").bounding_box()
 step=await p.locator(".cr-stepper").bounding_box()
 assert pos and step and step["x"] <= pos["x"] <= step["x"]+step["width"]
 await p.screenshot(path=str(o/f"recipe-{w}.png"),full_page=True)
 await p.locator('.cr-picker').click()
 await p.screenshot(path=str(o/f"recipe-picker-{w}.png"))
 await p.locator('dialog input').fill("gummyball")
 await p.get_by_role('option',name='Gummyballer').click()
 await p.locator('.craft-supplies>summary').click()
 await p.locator('.craft-stock').filter(has=p.locator('legend',has_text="Satisfying Vial")).locator('input').first.fill('3')
 await p.locator('.craft-stock').filter(has=p.locator('legend',has_text="Turpentine")).locator('input').nth(1).fill('1')
 await p.locator('.craft-supplies>summary').click()
 node=p.locator('li').filter(has=p.locator(':scope > div > details > summary > b',has_text='Caustic Wax')).first
 await node.locator(':scope > div > .cr-exclude').click()
 await p.evaluate("window.scrollTo(0,0)")
 await p.screenshot(path=str(o/f"recipe-mixed-{w}.png"),full_page=True)
 await p.locator('.cr-base').screenshot(path=str(o/f"recipe-base-{w}.png"))
 assert await p.locator('.cr-base .gain').count()>0
asyncio.run(run_guest("recipe",check,Path(sys.argv[1]), [(390,"ru","dark"),(768,"en","dark"),(1280,"ru","dark"),(1440,"en","dark")]))
