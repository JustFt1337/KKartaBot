"""Independent Studio import/validation with guest Chromium, offline HTTP fixture."""
import json,os,sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect
build=Path(sys.argv[1])
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
    p=b.new_page(viewport={"width":1280,"height":900})
    outbound=[]
    def route(r):
        u=urlparse(r.request.url)
        if u.hostname!="karta.test":
            outbound.append(u.hostname);r.abort();return
        if u.path=="/kk/v1/csrf":r.fulfill(json={"csrf":"synthetic"})
        elif u.path.startswith("/kk/"):r.fulfill(status=401,json={})
        else:
            f=build/("index.html" if u.path=="/" else Path(u.path).name)
            if f.is_file():r.fulfill(path=f)
            else:r.fulfill(status=404)
    p.route("**/*",route)
    p.add_init_script("localStorage.setItem('kk-lang','en')")
    p.goto("https://karta.test/#progression")
    cards=p.locator(".sg-card")
    expect(cards).to_have_count(4)
    status=p.locator(".sg footer [role=status]")
    def load(edges,nodes=(("a",0),("b",1),("c",1))):
        payload={"schema":"kk.studio/1","nodes":[dict(id=n,position={"x":i*250,"y":0},data={"name":n,"kind":k,"done":False}) for i,(n,k) in enumerate(nodes)],"edges":[dict(source=a,target=z) for a,z in edges]}
        p.locator(".sg footer input[type=file]").set_input_files({"name":"qa.json","mimeType":"application/json","buffer":json.dumps(payload).encode()})
    load([("b","a")])
    expect(status).to_contain_text("Not every node leads to a goal")
    load([("a","b"),("b","a")])
    expect(status).to_contain_text("Dependency cycle")
    p.get_by_role("button", name="Save draft", exact=True).click()
    expect(status).to_contain_text("Draft saved")
    expect(status).to_contain_text("Dependency cycle")
    load([("b","z")])
    expect(status).to_contain_text("Invalid studio file")
    expect(status).to_contain_text("Dependency cycle")
    expect(cards).to_have_count(3)
    p.locator("body").click(position={"x":5,"y":5})
    p.keyboard.press("Control+z")
    expect(cards).to_have_count(3)
    load([("b","a"),("c","a")])
    expect(status).to_contain_text("All paths lead to a goal")
    assert not outbound,outbound
    b.close()
print("Studio: live import accepts valid graphs, detects cycles and disconnected nodes, rejects dangling edges without replacing draft.")
