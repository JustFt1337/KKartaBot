"""python -m tests.w2_https ../KonturnayaKarta. Fixture identity, real loopback TLS."""

import argparse, asyncio, json, os, ssl, subprocess, tempfile
from pathlib import Path
from unittest.mock import patch
from aiohttp import web, ClientSession
from kk.accounts import Accounts, hashed, issue
from kk.api import application
from kk.cabinet import install, MemoryMail
from kk.pipeline import Local
from tests.test_telemetry import seed, NOW, AccountStats, token


async def main(client, manual_retry=False):
    with tempfile.TemporaryDirectory() as folder, patch.dict(
        os.environ, KK_MODE="local", KK_W2_LAB="1", KK_W26_REPORTS="1" if manual_retry else "0"
    ):
        root = Path(folder)
        cert, key = root / "cert.pem", root / "key.pem"
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-subj",
                "/CN=127.0.0.1",
                "-addext",
                "subjectAltName=IP:127.0.0.1",
                "-days",
                "1",
                "-keyout",
                key,
                "-out",
                cert,
            ],
            check=True,
            stderr=subprocess.DEVNULL,
        )
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        db = AccountStats(root / "local.sqlite", clock=lambda: NOW)
        seed(db, 2)
        if manual_retry:
            from kk import telegram_w26
            telegram_w26.install(db, local_diagnostics=True)
            with db.tx() as c:
                c.execute("INSERT INTO identities VALUES('u0','telegram','101',?)",(NOW,))
        accounts = Accounts(db, MemoryMail())
        with db.tx() as c:
            cookie = issue(c, "u0", "test", NOW)["_cookie"]
            c.execute(
                "INSERT INTO credentials VALUES(?,?)",
                ("u0", accounts.ph.hash("local-only")),
            )
        app = application(db, Local(), False)
        install(app, accounts)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        try:
            site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=tls)
            await site.start()
            origin = f"https://127.0.0.1:{runner.addresses[0][1]}"
            accounts.origin = origin
            proc = await asyncio.create_subprocess_exec(
                "node", client / "KartaUI/account/telemetry.mjs", origin, cert
            )
            assert await asyncio.wait_for(proc.wait(), 30) == 0
            async with ClientSession() as session:
                headers = {
                    "Cookie": "__Host-kk=" + cookie,
                    "X-CSRF": hashed("csrf:" + cookie),
                    "Origin": origin,
                }

                async def post(op, body, status=200, auth=headers):
                    async with session.post(
                        origin + "/kk/v2/" + op,
                        headers=auth,
                        json=body,
                        ssl=ssl.create_default_context(cafile=cert),
                    ) as response:
                        assert response.status == status, (op, response.status)
                        return await response.json()

                pid = dict(pid="p0")
                latest = await post("latest", pid)
                assert latest["rows"][0]["honey"] == "777"
                if os.getenv("KK_TEST_NATIVE")=="1":
                    row=(await post("latest",dict(**pid,view="overview")))["rows"][0]
                    assert row["stock"]["items"]=={"Ticket":"0","Treat":"32270000000","RoyalJelly":"9007199254740993"}
                    assert row["overview"]["items"]["nectar"]=={"Comforting":0}
                    assert row["gear"]["items"]["quests"]["Dapper Bear"]==12
                    card=(await post("latest",dict(**pid,view="card")))["rows"][0]
                    assert "gear" not in card and "stock" not in card and card["overview"]["items"]["field"]=="Clover Field"
                    if os.getenv("KK_WEBSITE_W1")=="1":
                        from playwright.async_api import async_playwright, expect
                        async with async_playwright() as pw:
                            browser=await pw.chromium.launch(executable_path=os.getenv("W1_BROWSER"),args=["--no-sandbox"])
                            context=await browser.new_context(ignore_https_errors=True)
                            await context.add_cookies([dict(name="__Host-kk",value=cookie,url=origin,
                                secure=True,httpOnly=True,sameSite="Strict")])
                            await context.route("**/*",lambda route:route.continue_() if route.request.url.startswith(origin+"/") else route.abort())
                            page=await context.new_page()
                            await page.goto(origin+"/account")
                            await expect(page.locator(".account .nums strong")).to_have_text("777")
                            await page.locator(".account").click()
                            await expect(page.locator(".ov .stock")).to_contain_text("Ticket")
                            for item, digits in (("Ticket","0"),("Treat","32270000000"),("Royal","9007199254740993")):
                                button = page.locator(".ov .stock > div").filter(has_text=item).locator(".exact")
                                assert "".join(filter(str.isdigit,await button.get_attribute("title"))) == digits
                            await expect(page.locator(".ov .shop")).to_contain_text("Kazoo")
                            await expect(page.locator(".ov .pots")).to_contain_text("Clover Field")
                            await expect(page.locator(".ov .quests")).to_contain_text("12")
                            await page.locator(".ov .medals button").click()
                            await expect(page.locator(".ov .mods")).to_contain_text("+10% Pollen")
                            await page.locator(".ov-return button").last.click()
                            await expect(page.locator(".kkgraph canvas")).to_be_visible()
                            await page.locator(".kkgraph canvas").hover()
                            await browser.close()
                            print("Synthetic game cache → Luau → TLS → SQLite → owner cards and overview OK")
                await post("latest", dict(pid="p1"), 403)
                await post("latest", pid, 403, {})
                device = {"Authorization": "Bearer " + token(0)}
                await post("permissions", {"schema": 1, "private": "x"}, 422, device)
                await post(
                    "permissions", {"schema": 1, "extra": "x" * 17000}, 413, device
                )
                await post(
                    "export", dict(**pid, section="latest", password="wrong"), 401
                )
                result = await post(
                    "export", dict(**pid, section="latest", password="local-only")
                )
                assert result == latest
                if manual_retry:
                    rows = (await post("reports", pid))["rows"]
                    assert len(rows) == 1 and rows[0]["id"] == "a"*32 and rows[0]["reason"] == "unknown"
                    note = telegram_w26.latest(db,101,"p0")
                    assert note and note["reason"] == "unknown"

                    class ReceiptLocal(Local):
                        async def document(self,chat,name,mime,body):
                            assert chat == 101 and json.loads(body) == {
                                "schema":"kk.diagnostics.receipt/1", "reason":"unknown", "received_at": NOW
                            }
                            return await super().document(chat,name,mime,body)

                    local = ReceiptLocal()
                    await telegram_w26.Documents(db,local).send(101,note["ref"],98765)
                    assert local.count == 1
                await post("erase", dict(**pid, rev=1, password="local-only"))
                if manual_retry:
                    assert not db.w26_receipts.candidates("p0", NOW)
                    print("Luau manual incident → local TLS retry → one SQLite event → local JSON → erase OK")
                assert not (await post("latest", pid))["rows"]
                with db.tx() as c:
                    c.execute("DELETE FROM devices WHERE did='d0'")
                await post("permissions", {"schema": 1}, 401, device)
                print(
                    "TLS owner, device, isolation, export, deletion and revocation OK"
                )
        finally:
            await runner.cleanup()


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("client", type=Path)
    parser.add_argument("--manual-retry",action="store_true",help="Require the paired W2.6 Luau client acceptance case")
    args=parser.parse_args()
    asyncio.run(main(args.client.resolve(), args.manual_retry))
