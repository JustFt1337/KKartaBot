"""Run after npm run build. Synthetic Chromium acceptance only."""

from native_visual import serve, at, sync_playwright, Path, os
import math, sys

sys.path.insert(0, "..")
from kk.graph import icons

out = Path(os.environ["W2_SCREENSHOTS"])
out.mkdir(parents=True, exist_ok=True)


def route(r):
    url = r.request.url
    if url.endswith("/graph"):
        events = [
            [at - 2100, "disconnect", at - 2100],
            [at - 2100, "unknown_gap", at - 1920],
            [at - 1920, "reconnect", at - 1920],
            [at - 600, "server_hop", at - 600],
        ]
        points = []
        h = 10**22
        for t in range(0, 3601, 5):
            if 1500 < t < 1680:
                continue
            y = int(3e6 * (1 + math.sin(t / 56)) ** 3 + 1e6 * math.sin(t / 8))
            h += 5 * y
            points.append(
                [
                    at - 3600 + t,
                    str(h),
                    str(y) if t not in (0, 1680) else None,
                    str(round(t % 245 / 2.5)),
                    t == 1680,
                    "gather" if t % 600 < 480 else "convert",
                    dict(haste=1 + (t // 45) % 10, focus=1 + (t // 75) % 10),
                ]
            )
        return r.fulfill(
            json=dict(
                icons=icons(),
                points=points,
                events=events,
                coverage=0.95,
                phases=dict(gather=2700, convert=720, unknown=180),
            )
        )
    if "/w1/art-" in url:
        return r.fulfill(path=Path("../kk/w1") / url.split("/")[-1])
    if url.endswith("/stats"):
        return r.fulfill(path=Path("../kk/w1/index.html"))
    return serve(r)


with sync_playwright() as pw:
    b = pw.chromium.launch(
        executable_path=os.getenv("W1_BROWSER", "/usr/bin/chromium"),
        args=["--no-sandbox"],
    )
    p = b.new_page(accept_downloads=True)
    p.set_default_timeout(5000)
    p.route("**/*", route)
    p.on("pageerror", lambda e: print(e))
    p.goto("https://fixture.invalid/account")
    p.evaluate('sessionStorage.setItem("kk.overview.1","0")')
    for width in (390, 768, 1280, 1440, 1920):
        p.set_viewport_size(dict(width=width, height=1000))
        p.reload()
        p.locator(".metrics-strip").wait_for()
        p.wait_for_timeout(500)
        p.screenshot(path=out / f"Overview-{width}.png", full_page=True)
        p.get_by_role("button", name="График", exact=True).click()
        canvas = p.locator(".kkgraph canvas")
        canvas.wait_for()
        p.wait_for_timeout(200)
        p.screenshot(path=out / f"Graph-{width}.png", full_page=True)
        print(width, p.evaluate("document.documentElement.scrollWidth"))
        p.locator(".kkgraph").get_by_text("3 ч", exact=True).click()
        canvas.hover()
        p.get_by_text("+", exact=True).first.click()
        p.locator(".kkgraph input[type=range]").press("Home")
        p.get_by_text("Баланс Δ/ч", exact=True).click()
        with p.expect_download() as dl:
            p.locator(".kkgraph").get_by_text("↓ PNG").click()
        assert dl.value.path().stat().st_size > 5000
    p.goto("https://fixture.invalid/stats")
    p.wait_for_timeout(500)
    if p.locator("details summary").count():
        p.locator("details summary").first.click()
        p.wait_for_timeout(300)
    p.screenshot(path=out / "Settings.png", full_page=True)
    b.close()
