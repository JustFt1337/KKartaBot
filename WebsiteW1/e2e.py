"""Run PYTHONPATH=. python WebsiteW1/e2e.py after npm run build. Disposable TLS origin only."""

import asyncio, os, ssl, subprocess, tempfile
from pathlib import Path
import pyotp
from aiohttp import web
from playwright.async_api import async_playwright
from kk.accounts import Accounts, secret
from kk.account_stats import AccountStats
from kk.cabinet import MemoryMail, install
from kk.api import application
from kk.pipeline import Local


async def run(folder):
    os.environ["KK_WEBSITE_W1"] = "1"
    import time

    now = int(time.time())
    out = Path(os.getenv("W1_OUTPUT", folder))
    out.mkdir(exist_ok=True, parents=True)
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            "key",
            "-out",
            "cert",
        ],
        cwd=folder,
        stderr=subprocess.DEVNULL,
        check=True,
    )
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(folder / "cert", folder / "key")
    db = AccountStats(folder / "test.sqlite", clock=lambda: now)
    mail = MemoryMail()
    accounts = Accounts(db, mail, "https://127.0.0.1:18443")
    origin = accounts.origin
    app = application(db, Local(), False)
    install(app, accounts)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 18443, ssl_context=tls).start()
    errors = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            executable_path=os.getenv("W1_BROWSER"), args=["--no-sandbox"]
        )

        async def open_page(width=390, record=True):
            size = dict(width=width, height=844 if width < 800 else 1000)
            context = await browser.new_context(
                ignore_https_errors=True,
                base_url=origin,
                viewport=size,
                **(
                    dict(record_video_dir=folder, record_video_size=size)
                    if record and out != folder
                    else {}
                )
            )
            page = await context.new_page()
            page.set_default_timeout(9000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on(
                "console",
                lambda m: (
                    errors.append(m.text[:90])
                    if "Content Security Policy" in m.text
                    else None
                ),
            )
            return page

        async def finish(p, name):
            video = p.video
            await p.context.close()
            if video:
                await video.save_as(out / (name + ".webm"))

        async def shot(p, name):
            await p.wait_for_timeout(450 if out != folder else 50)
            assert await p.evaluate(
                "document.documentElement.scrollWidth<=innerWidth+1"
            ), name
            await p.screenshot(path=out / (name + ".png"), full_page=True)

        async def goto(p, path):
            await p.goto(path)
            await p.wait_for_selector("main:not([aria-busy]):not(:has(> .brand))")

        async def submit(p, selector, op):
            async with p.expect_response(
                lambda r: r.url == origin + "/kk/v1/" + op
            ) as event:
                await p.locator(selector).first.click()
            r = await event.value
            assert r.status == 200, (op, r.status, (await r.json()).get("error"))
            return await r.json() if op in ("admin", "telegram/link/start") else None

        async def register(p, name, password):
            await goto(p, "/register")
            await p.fill("[name=username]", name)
            await p.fill("[name=email]", name + "@example.invalid")
            await p.check("[name=consent]")
            await p.wait_for_timeout(650 if out != folder else 50)
            await submit(p, "form button", "register/start")
            await p.wait_for_timeout(700 if out != folder else 50)
            await goto(p, mail.messages[-1][1])
            await p.fill("[name=password]", password)
            await p.wait_for_timeout(600 if out != folder else 50)
            assert await p.locator("form button[type=submit]").first.is_disabled()
            await p.click(".pickerbtn")
            await p.wait_for_selector("#candidates button")
            for group, expected in ((0, 46), (1, 13), (2, 12), (0, 46)):
                await p.locator("#avatar-tabs button").nth(group).click()
                await p.wait_for_function("(n) => document.querySelectorAll('#candidates img').length === n", arg=expected)
                await p.locator("#candidates img").evaluate_all(
                    "nodes => Promise.all(nodes.map(img => {img.loading='eager';return img.decode()}))"
                )
            if os.getenv("W211_REVIEW"):
                await shot(p, "Catalog-" + str(p.viewport_size["width"]))
            await p.click("#candidates button:first-child")
            await p.click("dialog button.primary")
            await submit(p, "form button[type=submit]", "register/finish")
            await p.wait_for_url(origin + "/account")
            await p.wait_for_selector("article main")

        async def login(p, name, password, path="/login"):
            await goto(p, path)
            await p.fill("[name=login]", name)
            await p.fill("[name=password]", password)
            await p.wait_for_timeout(450 if out != folder else 50)
            await submit(p, "form button", "login")
            await p.wait_for_selector("article main")

        try:
            if os.getenv("W211_REVIEW"):
                for width in (390, 1440):
                    username = "Demo" + str(width)
                    password = secret()
                    p = await open_page(width)
                    await register(p, username, password)
                    with db.tx() as c:
                        uid = c.execute("SELECT uid FROM users WHERE username=?", (username,)).fetchone()[0]
                        c.execute("INSERT INTO licenses(uid,license_id,status,issued,activated,slots,features,source,comment) VALUES(?,?,'active',?,?,100,'[]','fixture','')",
                                  (uid, secret(), now, now))
                    await finish(p, "Register-" + str(width))
                    p = await open_page(width)
                    for step in ("First", "Again"):
                        pair = await (await p.request.post("/kk/v1/pair", data=dict(
                            name="KARTA · Desktop", kind="Desktop", username="BeeTest",
                            display="Bee", roblox="123"))).json()
                        url = "/pair#" + pair["user_code"]
                        if step == "First":
                            await goto(p, url)
                            await p.fill("[name=login]", username)
                            await p.fill("[name=password]", password)
                            await shot(p, "Login-" + str(width))
                            await submit(p, "form button[type=submit]", "login")
                        else:
                            await goto(p, url)
                        await p.wait_for_selector(".pair-grid button[type=submit]")
                        assert not await p.locator("[type=password],[name=pid],[name=name]").count()
                        await shot(p, step + "-" + str(width))
                        await submit(p, ".pair-grid button[type=submit]", "pair/decision")
                        await p.wait_for_selector("text=Устройство подтверждено")
                        grant = await (await p.request.post("/kk/v1/pair/poll",
                            data={"device_code":pair["device_code"]})).json()
                        data = await (await p.request.post("/kk/v1/device", data={},
                            headers={"Authorization":"Bearer " + grant["token"]})).json()
                        assert (data["used"], data["free"], data["avatar_label"]) == (1,99,"Baby Bee")
                        await shot(p, "Approved-" + str(width))
                        await goto(p, "/devices")
                        await p.wait_for_selector("[name=name]")
                        assert await p.locator("[name=name]").count() == (1 if step == "First" else 2)
                        await shot(p, "Devices-" + str(width))
                    await finish(p, "Connect-" + str(width))
                assert not errors, errors[:3]
                return
            a = await open_page(1440, False)
            owner = secret()
            await register(a, "owner", owner)
            with db.tx() as c:
                uid = c.execute(
                    "SELECT uid FROM users WHERE username='owner'"
                ).fetchone()[0]
            seed = pyotp.random_base32()
            accounts.mfa[uid] = seed
            accounts.bootstrap_owner(uid)
            await a.context.close()
            a = await open_page(1440)
            await login(a, "owner", owner, "/admin")
            key_label = await a.locator('[name=action] option[value=keys]').inner_text()
            await a.locator("label:has([name=action]) .select").click()
            await a.get_by_role("option", name=key_label, exact=True).click()
            await a.fill("[name=count]", "3")
            await a.fill("[name=slots]", "2")
            await a.fill("[name=password]", owner)
            await a.check("[name=confirm]")
            await a.evaluate("window.scrollTo(0,0)")
            await shot(a, "Administration")
            await a.locator("[name=otp]").scroll_into_view_if_needed()
            await a.fill("[name=otp]", pyotp.TOTP(seed).at(now))
            batch = await submit(a, "form button[type=submit]", "admin")
            assert len(batch["keys"]) == 3
            await a.wait_for_timeout(500 if out != folder else 50)
            await a.evaluate("window.scrollTo(0,document.body.scrollHeight)")
            await a.wait_for_timeout(1600 if out != folder else 50)
            await finish(a, "Keys")
            print("admin pass", flush=True)
            p = await open_page()
            password = secret()
            await register(p, "MiraBee", password)
            await p.wait_for_timeout(750 if out != folder else 50)
            await p.locator("article header .account-menu").click()
            await submit(p, 'dialog button:has-text("Выйти")', "logout")
            await p.wait_for_url(origin + "/login")
            await login(p, "MiraBee", password)
            assert await p.locator("main h1").inner_text() == "Игровые аккаунты"
            await p.wait_for_timeout(750 if out != folder else 50)
            await finish(p, "Registration")
            p = await open_page()
            await login(p, "MiraBee", password, "/activate")
            await p.fill("[name=key]", batch["keys"][0])
            await p.wait_for_timeout(600 if out != folder else 50)
            await submit(p, "form button[type=submit]", "activate")
            await p.wait_for_url(origin + "/license")
            await shot(p, "License")
            await p.wait_for_timeout(900 if out != folder else 50)
            await goto(p, "/profiles")
            await p.fill("[name=name]", "Pine Tree")
            await submit(
                p, "form:has(input[name=name]) button[type=submit]", "profiles"
            )
            await p.wait_for_selector("input[type=checkbox]")
            await p.wait_for_timeout(600 if out != folder else 50)
            await finish(p, "Activation")
            print("activation pass", flush=True)
            p = await open_page()
            client = os.getenv("W1_CLIENT")
            if client:
                subprocess.run(
                    [
                        "python",
                        str(Path(client) / "KartaUI/account/build.py"),
                        str(folder / "client"),
                        "--origin",
                        origin,
                        "--bot",
                        "KK_review_bot",
                    ],
                    check=True,
                )
                host = await asyncio.create_subprocess_exec(
                    "node",
                    "WebsiteW1/device.mjs",
                    str(folder / "client"),
                    str(folder / "cert"),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                )

                async def receive():
                    return (
                        (await asyncio.wait_for(host.stdout.readline(), 15))
                        .decode()
                        .strip()
                    )

                link = await receive()
                assert link.startswith(origin + "/pair#")
                await login(p, "MiraBee", password, link)
            else:
                pair = await (
                    await p.request.post(
                        "/kk/v1/pair", data={"name": "KartaUI · API test"}
                    )
                ).json()
                await login(p, "MiraBee", password, "/pair#" + pair["user_code"])
            await p.wait_for_selector("label:has([name=pid]) .select")
            await shot(p, "Pairing")
            await submit(p, "form button[type=submit]", "pair/decision")
            if client:
                host.stdin.write(b"continue\n")
                assert await receive() == "authorized"
            else:
                device = await (
                    await p.request.post(
                        "/kk/v1/pair/poll", data={"device_code": pair["device_code"]}
                    )
                ).json()
                headers = {"Authorization": "Bearer " + device["token"]}

                async def check_device():
                    return (
                        await p.request.post("/kk/v1/device", headers=headers, data={})
                    ).status

                assert await check_device() == 200
            await p.wait_for_timeout(800 if out != folder else 50)
            await goto(p, "/account")
            await shot(p, "Mobile")
            await p.wait_for_timeout(800 if out != folder else 50)
            await goto(p, "/devices")
            await submit(p, "form button.danger[type=submit]", "revoke")
            if client:
                host.stdin.write(b"continue\n")
                assert await receive() == "revoked"
                assert await host.wait() == 0
                print("PR42 Luau Device TLS grant + revoke pass", flush=True)
            else:
                assert await check_device() in (401, 403)
            await finish(p, "Pairing")
            print("pair pass", flush=True)
            p = await open_page(1440, False)
            await login(p, "MiraBee", password, "/settings")
            await p.locator('button:has-text("Аватар")').click()
            await p.locator(".catalog button").first.click()
            await p.locator("dialog button.primary").click()
            await p.locator("main > .tabs button").nth(1).click()
            assert await p.locator(".theme-choice").count() == 0
            assert await p.get_attribute("body", "data-theme") == "dark"
            await p.locator("main > .tabs button").first.click()
            await p.fill("textarea", "Pine Tree Forest")
            async with p.expect_navigation():
                await submit(p, "form button.primary:not([type=button])", "settings")
            await p.wait_for_selector("textarea")
            assert await p.input_value("textarea") == "Pine Tree Forest"
            assert await p.get_attribute("body", "data-skin") == "Native"
            assert (
                await p.locator('.avatar img[alt="Baby Bee"]').first.evaluate("(img) => img.decode().then(() => img.naturalWidth > 0)")
            )
            await shot(p, "Account")
            await goto(p, "/account")
            await p.get_by_role("button", name="Таблица", exact=True).click()
            assert await p.locator(".rows .account").count() == 1
            await p.get_by_role("button", name="Сетка", exact=True).click()
            await p.locator(".grid .account").click()
            if os.getenv("KK_W2_LAB") == "1" and os.getenv("KK_MODE") == "local":
                await p.locator('[data-live="native"]').get_by_text(
                    "Статистика выключена"
                ).wait_for()
            else:
                assert await p.locator(".metrics .exact").count() == 0
                assert "—" in await p.locator(".metrics").inner_text()
            await p.locator("main > details > summary").click()
            await p.locator("main > details .tabs button").nth(1).click()
            if os.getenv("KK_W2_LAB") == "1" and os.getenv("KK_MODE") == "local":
                notebook = p.locator('[data-live="snapshots"]')
                await notebook.get_by_role("button", name="Показать снимки").click()
                await notebook.get_by_text("Нет разрешения на чтение снимков.", exact=False).wait_for()
            else:
                assert await p.locator("main section .row").count() == 13
            await p.locator('.ov .back').click()
            await shot(p, "Desktop")
            await goto(p, "/admin")
            assert not await p.locator("[name=action]").count()
            await goto(p, "/")
            await shot(p, "Store")
            await p.click(".client")
            await p.keyboard.press("Escape")
            await goto(p, "/#builder")
            await p.click('.select[aria-label="Bee"]')
            assert await p.get_by_role("option").count() == 46
            await p.get_by_role("combobox").fill("Music")
            assert await p.get_by_role("option").count() == 1
            await p.keyboard.press("Enter")
            await p.locator(".inspector h2", has_text="Music Bee").wait_for()
            await p.locator('[aria-label="Bee"]').press("ArrowDown")
            await p.locator('[data-filter=rarity]', has_text="Mythic").click()
            assert await p.get_by_role("option").count() > 0
            assert all("Mythic" in row for row in await p.get_by_role("option").all_inner_texts())
            await p.keyboard.press("Escape")
            assert await p.locator(".cell").count() == 50
            await shot(p, "Hive")
            await goto(p, "/security")
            await p.fill("section [name=email]", "new@example.invalid")
            await p.fill("section [name=password]", password)
            await submit(p, "section form button", "email/start")
            await goto(p, mail.messages[-1][1])
            await p.wait_for_selector("section form:not(:has(input)) button")
            await submit(p, "section form button", "email/finish")
            await p.wait_for_url(origin + "/login")
            await goto(p, "/recover")
            await p.fill("[name=email]", "new@example.invalid")
            await submit(p, "form button", "recover/start")
            await goto(p, mail.messages[-1][1])
            password = secret()
            await p.fill("[name=password]", password)
            await submit(p, "form button", "recover/finish")
            await p.wait_for_url(origin + "/login")
            await login(p, "MiraBee", password, "/security")
            await p.locator(".phase form").first.locator("input[name=password]").fill(
                password
            )
            challenge = await submit(
                p, ".phase form button[type=submit]", "telegram/link/start"
            )
            accounts.bot(
                "7777",
                "confirm",
                dict(request_id=challenge["url"].split("=")[1], code=challenge["code"]),
            )
            await submit(p, ".phase form button[type=submit]", "telegram/link/finish")
            await submit(p, ".phase form button[type=submit]", "telegram/link/finish")
            await p.wait_for_url(origin + "/account")
            await goto(p, "/security")
            await p.get_by_text("7777", exact=True).wait_for()
            print("email, recovery, Telegram application confirmation pass", flush=True)
            await goto(p, "/stats")
            await p.check("[name=upload]")
            await p.check("[name=auto]")
            await submit(p, "section form button", "stats/configure")
            await goto(p, "/stats")
            await p.wait_for_selector("[name=auto]:checked")
            if os.getenv("KK_W2_LAB") == "1" and os.getenv("KK_MODE") == "local":
                panel = p.locator("details[data-lab=telemetry]").first
                await panel.locator("summary").click()
                for key in ("stats", "history", "bag"):
                    await panel.locator(f"[name=lab-{key}]").check()
                async with p.expect_response(origin + "/kk/v2/consent") as saved:
                    await panel.locator("button").click()
                assert (await saved.value).status == 200
                await goto(p, "/stats")
                await panel.locator("summary").click()
                assert await panel.locator("[name=lab-history]").is_checked()
                assert not await panel.locator("[name=lab-diagnostics]").is_checked()
                print("W2 consent pass", flush=True)
            await goto(p, "/settings")
            await p.locator("main > .tabs button").nth(4).click()
            await p.check("[name=public]")
            async with p.expect_navigation():
                await submit(p, "form button.primary:not([type=button])", "settings")
            await p.locator("main > .tabs button").nth(4).click()
            await p.locator('a[href^="/#member-"]').click()
            await p.get_by_text("Pine Tree Forest", exact=True).wait_for()
            for path in (
                "/account",
                "/profiles",
                "/security",
                "/stats",
                "/settings",
                "/devices",
                "/license",
            ):
                await goto(p, path)
                await p.wait_for_timeout(100)
                for w in (320, 390, 768, 1024, 1440):
                    await p.set_viewport_size(dict(width=w, height=844))
                    assert await p.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth+1"
                    ), (path, w)

            await p.set_viewport_size(dict(width=320, height=844))
            await p.locator("article header button[aria-label=Menu]").click()
            await p.keyboard.press("Escape")
            await p.context.close()
            p = await open_page(390, False)
            from io import BytesIO
            from PIL import Image, ImageChops, ImageStat

            baseline = Path("WebsiteW0/index.html").resolve().as_uri()
            # Compare both apps with the same viewport and font. Navigate between
            # tools in-page so geometry checks do not repeatedly bootstrap sessions.
            for width, height in ((390, 844), (1440, 900)):
                await p.set_viewport_size(dict(width=width, height=height))
                geometry = {}
                frames = []
                for base in (baseline, origin + "/"):
                    await p.goto(base)
                    await p.wait_for_selector(".studio-window")
                    await p.evaluate("document.fonts.ready")
                    raw = await p.locator(".studio-window").screenshot()
                    frames.append(
                        Image.open(BytesIO(raw)).convert("RGB").resize((406, 274))
                    )
                    for name, selectors in {
                        "home": [".hero", ".studio-window", ".tile"],
                        "builder": [".comb", ".inspect", ".cell"],
                        # Recipe recovery has a different layout; see tests/craft_browser.py.
                        # W3 adds partial progress and a grouped form. Compare the shared
                        # shell here, and test the changed controls in tests/bond_browser.py.
                        "bond": [".split"],
                        # W4 intentionally removes fixture positions from normal W1.
                        # Both ranking routes are covered by tests/rank_source_browser.py.
                    }.items():
                        if name != "home":
                            await p.evaluate("key => {location.hash=key}", name)
                        await p.locator(selectors[0]).first.wait_for()
                        await p.evaluate("document.fonts.ready")
                        metrics = await p.evaluate("""selectors => selectors.map(s => {
                            const r=document.querySelector(s).getBoundingClientRect();
                            return [r.x,r.y,r.width,r.height].map(Math.round)
                        })""", selectors)
                        if base == baseline:
                            geometry[name] = metrics
                        else:
                            for a, b in zip(geometry[name], metrics):
                                # The Hive Lab subnav now precedes the renderer. Preserve geometry
                                # within the renderer while allowing the intentional vertical offset.
                                indices = (0, 2) if name == "bond" else (0, 2, 3) if name == "builder" else (0, 1, 2, 3)
                                assert max(abs(a[i]-b[i]) for i in indices) <= 1, (width,name,a,b)
                            if name == "bond":
                                await p.locator(".bond-fields input").first.wait_for()
                                assert await p.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                delta = ImageStat.Stat(ImageChops.difference(*frames)).mean
                print("W0.3 Studio crop", width, delta, flush=True)
                assert max(delta) < 8
            await goto(p, "/#product")
            await p.get_by_role("button", name="Palette").click()
            await p.wait_for_selector("dialog .studio-window")
            await p.keyboard.press("Escape")
            for lang in ("ru", "en"):
                for skin in ("Graphite", "Soft Glass", "Native"):
                    for mode in ("light", "dark", "system"):
                        await p.evaluate(
                            """([lang,skin,theme])=>{
                          localStorage.setItem('kk-lang',lang)
                          localStorage.setItem('kk-theme',JSON.stringify({skin,theme,motion:false}))
                        }""",
                            [lang, skin, mode],
                        )
                        await goto(p, "/")
                        assert await p.get_attribute("html", "lang") == lang
                        assert await p.get_attribute("body", "data-skin") == "Native"
                        assert await p.get_attribute("body", "data-theme") == "dark"
                        assert await p.evaluate("JSON.parse(localStorage.getItem('kk-theme')).theme") == mode
                        for w in [320, 390, 768, 1024, 1440, 1920]:
                            await p.set_viewport_size(dict(width=w, height=844))
                            assert await p.evaluate(
                                "document.documentElement.scrollWidth<=innerWidth+1"
                            ), (lang, skin, mode, w)
            for path in (
                "/register",
                "/login",
                "/#builder",
                "/#recipe",
                "/#bond",
                "/#advisor",
                "/#product",
                "/#docs",
            ):
                await goto(p, path)
                for w in (320, 390, 768, 1440):
                    await p.set_viewport_size(dict(width=w, height=844))
                    assert await p.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth+1"
                    ), (path, w)
            print("108 store + 32 route width checks", flush=True)
            assert not errors, errors[:3]
            print("settings + store + hive pass", flush=True)
        except Exception:
            print("errors", errors[:4])
            for ctx in browser.contexts:
                for pg in ctx.pages:
                    print(
                        pg.url.split("#")[0],
                        await pg.locator("h1,h2,#status").all_text_contents(),
                    )
                    await pg.screenshot(path=out / "failure.png")
            raise
        finally:
            await browser.close()
            await runner.cleanup()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(run(Path(tmp)))
