"""Portable geometry comparison. Run from WebsiteW1 after npm run build and node review/build.mjs."""
import json
import math
import os
import subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright

# The review module runs only here. No fixture import from the application.
demo=json.loads(subprocess.check_output(["node","--input-type=module","-e",
    'import * as d from "./review/demo.ts"; console.log(JSON.stringify(d))']))
cards=json.loads(Path("review/Cards.tsx").read_text().split("sampleProfiles = ",1)[1].split(" as const",1)[0])
profiles=[dict(name=x[0],pid=str(i),active=1,roblox=None) for i,x in enumerate(cards)]
user=dict(telemetry_lab=True,username="demo",display="JustFt",kkid=1,role="user",email="",telegram=None,
 avatar="cub:Noob Cub",badges=[],lang="ru",tz="Europe/Moscow",bio="",public=0,state="active",
 appearance=None,devices=[],license=dict(slots=6,status="active",ends=None,features=[]),profiles=profiles)
at=1800012726


def snapshot(items):
    return dict(items=items,at=at,expires=at+86400)


def latest(pid,view):
    i=int(pid)
    name,_,field,balance,rate,duration,_=cards[i]
    h,m,s=map(int,duration.split(":"))
    partial=i==4
    sid=f"{i:032x}"
    session=dict(sid=sid,elapsed=3600*h+60*m+s,coverage=None if partial else "0.984",
                 net=None,honey_hour=str(int(rate.replace(",",""))*10**10) if rate else None,
                 ended=at if i==5 else None)
    row=dict(pid=pid,sid=sid,at=at,honey="0" if partial else str(int(balance.replace(",",""))*10**10+121480440),
             fresh=i!=5,session=session,pollen=None if partial else "346500000",
             capacity=None if partial else "525000000",bag_percent=None if partial else "66")
    nectar=demo["nectar"]
    state=dict(nectar={k:v*60 for k,c,v in (nectar[:1] if partial else nectar)})
    if not partial:
        state.update(planters=[dict(name=k,field=f+" Field",growth=p,nectar=nectar[j][0]) for k,f,p,_,j in demo["pots"]],
                     blender=dict(name="Enzymes",count=100,estimate=64,remaining=10800))
        if i<4:
            state["field"]=field
        if view=="overview":
            row.update(stock=snapshot({k.replace(" ",""):n for k,n,d in demo["inventory"]}),
                       changes={k.replace(" ",""):d for k,n,d in demo["inventory"]})
    if view=="overview":
        gear=dict(amulets={k:dict(name=a[0]+" Amulet",mods=a[1:]) for k,a in zip(
            ["Star","Moon","Ant","King Beetle","Shell","Stick Bug","Cog"],demo["amulets"][:2] if partial else demo["amulets"])})
        if not partial:
            gear.update(quests=dict(demo["quests"]),shop=[dict(name=k,quality=round(float(v)*2000)) for k,v in demo["shop"]])
        row["gear"]=snapshot(gear)
    if view=="card":
        if i>=4:
            state.pop("planters",None)
        else:
            def sample(j):
                v=j/37+math.sin(j*.55+i)*.086+math.cos(j*2.9+i)*.04+math.sin(j*.21)*.065
                return str(round(10**8*(0 if j==0 else 1 if j==37 else min(1,max(0,v)))))
            row["plot"]=[sample(j) for j in range(38)]
    row["overview"]=snapshot(state)
    return dict(rows=[row],rev=1,next_cursor=None)


def serve(route):
    path=route.request.url.split(".invalid/",1)[1]
    if path=="kk/v1/me": return route.fulfill(json=user)
    if path=="kk/v1/csrf": return route.fulfill(json={"csrf":"synthetic"})
    if path=="kk/v2/preferences": return route.fulfill(json=dict(stats=True,inventory=True,bag=True,history=True,rev=1))
    if path=="kk/v2/latest":
        d=route.request.post_data_json
        if "pids" in d:
            return route.fulfill(json=dict(cards=[dict(latest(pid,"card"),prefs=dict(stats=True,inventory=True,bag=True,history=True,rev=1)) for pid in d["pids"]]))
        return route.fulfill(json=dict(latest(d["pid"],d["view"]),prefs=dict(stats=True,inventory=True,bag=True,history=True,rev=1)))
    if path=="account": file=Path("../kk/w1/index.html")
    elif path in ("w1/app.css","w1/app.js"): file=Path("../kk")/path
    elif path=="review/": file=Path(".overview-preview/review/index.html")
    elif path.startswith("assets/") and ".." not in path: file=Path(".overview-preview")/path
    else: return route.abort()
    return route.fulfill(path=file)


def run():
    out=Path(os.environ["W2_SCREENSHOTS"])
    out.mkdir(exist_ok=True,parents=True)
    records=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv("W1_BROWSER"),args=["--no-sandbox"])
        page=browser.new_page()
        page.route("**/*",serve)
        page.set_default_timeout(5000)
        page.goto("https://fixture.invalid/review/")
        for name,pid in (("accounts",""),("overview","0"),("partial","4"),("ended","5")):
            page.evaluate('pid=>{sessionStorage.setItem("overview-demo",pid);sessionStorage.setItem("kk.overview.1",pid)}',pid)
            selectors=[".ov-head",".metrics-strip",".medals",".rings",".ov-plant",".ov-box"] if pid else [".grid",".account"]
            for width in (390,768,1280,1440,1920):
                page.set_viewport_size(dict(width=width,height=950))
                metrics=[]
                for mode in ("review/","account"):
                    page.goto("https://fixture.invalid/"+mode)
                    page.locator(selectors[0]).first.wait_for()
                    page.wait_for_load_state("networkidle")
                    page.evaluate("document.fonts.ready")
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),(name,width,mode)
                    metrics.append(page.evaluate("""ss=>ss.map(s=>{let r=document.querySelector(s).getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round)})""",selectors))
                    page.screenshot(path=out/f"{mode.strip('/')}-{name}-{width}.png",full_page=True,animations="disabled")
                records.append(dict(name=name,width=width,selectors=selectors,review=metrics[0],account=metrics[1]))
        browser.close()
    (out/"geometry.json").write_text(json.dumps(records,indent=2))
    for record in records:
        for before,after in zip(record["review"],record["account"]):
            assert all(abs(a-b)<=1 for a,b in zip(before,after)),record


if __name__=="__main__":
    run()
