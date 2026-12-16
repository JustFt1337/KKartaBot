"""Reproducible local measurement. No real Telegram or credentials."""

import asyncio
import json
import resource
import statistics
import tempfile
import time
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from kk.api import application
from kk.pipeline import Local, Worker
from kk.protocol import wire
from kk.storage import DEFAULT, Store

from .test_s1 import NOW, grant


async def main():
    with tempfile.TemporaryDirectory() as td:
        grants = [grant(n) for n in range(1, 35)]
        db = Store(Path(td) / "sample.sqlite", grants, lambda: NOW)
        for g in grants:
            db.update(g, 1, dict(DEFAULT, auto=True, upload=True))
        t = Local()
        worker = Worker(db, t)
        app = application(db, t, False)
        raw = wire("session", NOW, 2)
        small = wire("partial", NOW, 2)
        lag = []

        async def heartbeat():
            while True:
                ts = time.monotonic()
                await asyncio.sleep(0.02)
                lag.append(time.monotonic() - ts - 0.02)

        timer = asyncio.create_task(heartbeat())
        async with TestClient(TestServer(app)) as c:

            async def post(n, body):
                r = await c.post(
                    "/kk/stats",
                    headers={
                        "Authorization": f"Bearer test{n}",
                        "Content-Type": "application/json",
                    },
                    data=body,
                )
                await r.read()
                return r.status

            times = []
            cpu = time.process_time()
            start = time.monotonic()
            for n in range(1, 6):
                before = time.monotonic()
                assert await post(n, raw) == 202
                assert await worker.step()
                assert db.latest(grants[n - 1])["status"] == "sent"
                times.append(time.monotonic() - before)
            elapsed = time.monotonic() - start
            used = time.process_time() - cpu
            for n in range(1, 33):
                body = (
                    wire("partial", NOW + 1, 2) if n > 5 else wire("bag_full", NOW, 2)
                )
                if n <= 5:
                    db.update(
                        grants[n - 1],
                        2,
                        dict(DEFAULT, auto=True, upload=True, alerts=["bag_full"]),
                    )
                    body = wire("bag_full", NOW, 3)
                assert await post(n, body) == 202
            assert await post(33, small) == 503
            timer.cancel()
            print(
                json.dumps(
                    dict(
                        profile_runs=5,
                        seconds=times,
                        median=statistics.median(times),
                        cpu_s=used,
                        wall_s=elapsed,
                        peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                        / 1024,
                        max_loop_lag_ms=max(lag) * 1000,
                        queue=32,
                        overflow_status=503,
                        wire_bytes=len(raw),
                    ),
                    indent=2,
                )
            )


if __name__ == "__main__":
    asyncio.run(main())
