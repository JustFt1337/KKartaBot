"""End-to-end: synthetic device -> actual loopback TLS API -> SQLite -> signed-in Chromium. No production, remote APIs or existing DB."""
import asyncio, json, os, ssl, subprocess, tempfile, time
from pathlib import Path
from unittest.mock import patch
from aiohttp import web, ClientSession, TCPConnector
from playwright.async_api import async_playwright,expect
from kk.accounts import Accounts, secret
from kk.account_stats import AccountStats
from kk.api import application
from kk.cabinet import install,MemoryMail
from kk.pipeline import Local
from tests.test_telemetry import seed,token,opening,batch,prefs
from kk import telemetry

async def run():
    with tempfile.TemporaryDirectory() as d,patch.dict(os.environ, KK_MODE="local",KK_W2_LAB="1",KK_WEBSITE_W1="1"):
        tmp=Path(d); cert=tmp/"cert.pem"; key=tmp/"key.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1","-keyout",str(key),"-out",str(cert)],stderr=subprocess.DEVNULL,check=True)
        tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); tls.load_cert_chain(cert,key)
        now=[int(time.time())]; db=AccountStats(tmp/"qa.sqlite",clock=lambda:now[0]);seed(db,2)
        pw_local=secret(); accounts=Accounts(db,MemoryMail(),"https://127.0.0.1")
        with db.tx() as c:
            c.execute("UPDATE users SET username='QAObserver', lang='en' WHERE uid='u0'")
            c.execute("INSERT INTO credentials VALUES (?,?)",("u0",accounts.ph.hash(pw_local)))
            # The stock account fixtures consent to history; deliberately opt out before this exercise.
            pp=telemetry.owner(c,"u0","consent",prefs(rev=1,history=False),now[0])
        app=application(db,Local(),False);install(app,accounts)
        runner=web.AppRunner(app,access_log=None);await runner.setup()
        try:
            site=web.TCPSite(runner,"127.0.0.1",0,ssl_context=tls);await site.start()
            origin=f"https://127.0.0.1:{runner.addresses[0][1]}";accounts.origin=origin
            async with ClientSession(connector=TCPConnector(ssl=ssl.create_default_context(cafile=str(cert)))) as session:
                async def post(op,body):
                    async with session.post(origin+"/kk/v2/"+op,headers={"Authorization":"Bearer "+token(0)},json=body) as r:
                        assert r.status in (200, 202),(op,r.status);return await r.json()
                sid=(await post("sessions",opening(history=False)|{"rev":pp["rev"]}))["sid"]
                now[0]+=10
                amount="10000000000000000000000001"
                de=batch(sid,1,(0,amount),(10,amount));de["rev"]=pp["rev"]; de["points"][-1].update(pollen="0",capacity="100")
                await post("batches",de)
            with db.tx() as c:assert not c.execute("SELECT COUNT(*) FROM w_point").fetchone()[0]
            async with async_playwright() as pw:
                b=await pw.chromium.launch(executable_path=os.environ.get("W1_BROWSER"))
                try:
                    ctx=await b.new_context(ignore_https_errors=True,viewport={"width":390,"height":844},service_workers="block")
                    pg=await ctx.new_page();pg.set_default_timeout(6000)
                    problems=[]; ops=[]
                    pg.on("pageerror",lambda e:problems.append(str(e)))
                    async def keep_local(route):
                        if not route.request.url.startswith(origin+"/"):
                            problems.append("unexpected external origin");return await route.abort()
                        if "/kk/v2/" in route.request.url:
                            ops.append(route.request.url.split("/kk/v2/")[1])
                        await route.continue_()
                    await ctx.route("**/*",keep_local)
                    await pg.goto(origin+"/login");await pg.locator("[name=login]").fill("QAObserver")
                    await pg.locator("[name=password]").fill(pw_local);await pg.locator("form:has([name=login]) button.primary").first.click()
                    await pg.locator(".account").filter(has_text="p0").click()
                    view=pg.locator('[data-live="overview"]')
                    def dd(name):return view.locator("dl div").filter(has=pg.get_by_text(name,exact=True)).locator("dd")
                    await expect(dd("Honey balance")).to_have_text(f"{int(amount):,}")
                    await expect(dd("Pollen")).to_have_text("0")
                    await expect(dd("Backpack fill")).to_have_text("0%")
                    await expect(dd("Session net")).to_have_text("0")
                    await expect(view.get_by_text("Fresh observation",exact=True)).to_be_visible()
                    now[0]+=95
                    await view.get_by_role("button",name="Refresh").click();await expect(view.get_by_text("Stale observation",exact=True)).to_be_visible()
                    # Change consent through the actual owner controls in a second tab using the same signed-in context.
                    settings=await ctx.new_page();await settings.goto(origin+"/stats")
                    details=settings.locator("details[data-lab=telemetry]").first
                    await details.locator("summary").click();await details.locator("[name=lab-stats]").uncheck()
                    async with settings.expect_response(lambda r:r.url==origin+"/kk/v2/consent") as e:
                        await details.locator("button.primary").click()
                    assert (await e.value).status==200;await settings.close()
                    await pg.bring_to_front();await view.get_by_role("button",name="Refresh").click()
                    await expect(view.get_by_role("status")).to_contain_text("uploads are off")
                    assert not await view.locator("dd").count() and not problems, problems
                    assert not {"sessions-list","range"}.intersection(ops)
                    with db.tx() as c:
                        assert not c.execute("SELECT COUNT(*) FROM w_point").fetchone()[0]
                    print(json.dumps({"result":"pass","flow":"synthetic native DTO → loopback TLS device API → SQLite → actual Chromium login and /account → /stats consent revocation","checks":["latest-only-no-point-history","exact-large-balance","known-zero","fresh-to-stale","no-history-read","second-tab-revocation-hides-values"],"externalRequests":0},ensure_ascii=False))
                finally:await b.close()
        finally:await runner.cleanup()
if __name__=="__main__":asyncio.run(run())

