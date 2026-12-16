"""One-shot or hourly synthetic device. Localhost only."""

import argparse
import asyncio
import os
import time

from aiohttp import ClientSession

from .protocol import ALERTS, SCENES, wire
from .bootstrap import pilot_config


async def run(scene, hourly):
    base = "http://127.0.0.1:" + str(int(os.getenv("PORT", "8080"))) + "/kk/stats"
    secret = os.getenv("KK_TEST_SECRET")
    if not secret:
        secret = pilot_config(os.environ, os.getenv("KK_DB", "data/kk.sqlite"), "telegram")["secret"]
    headers = {
        "Authorization": "Bearer " + secret,
        "Content-Type": "application/json",
    }
    async with ClientSession(headers=headers) as client:
        while True:
            async with client.get(base + "/preferences", allow_redirects=False) as r:
                r.raise_for_status()
                prefs = await r.json()
            p = prefs["settings"]
            if p["upload"] and (scene not in ALERTS or scene in p["alerts"]):
                end = int(time.time())
                raw = wire(scene, end, prefs["rev"])
                for attempt in range(3):
                    try:
                        async with client.post(
                            base, data=raw, allow_redirects=False
                        ) as r:
                            print(r.status, await r.text(), flush=True)
                            if r.status not in (429, 503):
                                break
                            delay = int(r.headers.get("Retry-After", "5"))
                    except (OSError, asyncio.TimeoutError):
                        delay = 2 ** (attempt + 1)
                    await asyncio.sleep(delay)
            else:
                print("Upload or alert disabled", flush=True)
            if not hourly:
                return
            await asyncio.sleep(3600)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", choices=[*SCENES, *ALERTS], default="session")
    parser.add_argument("--hourly", action="store_true")
    a = parser.parse_args()
    asyncio.run(run(a.scene, a.hourly))
