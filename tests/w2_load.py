"""python -m tests.w2_load [cycles]. Loopback, synthetic devices, no external traffic."""

import asyncio, json, os, resource, shutil, sys, tempfile, time
from pathlib import Path
from unittest.mock import patch
from aiohttp.test_utils import TestClient, TestServer
from kk.accounts import Accounts
from kk.api import application
from kk.pipeline import Local
from kk.cabinet import install, MemoryMail
from tests.test_telemetry import seed, token, opening, batch, NOW, AccountStats, w


def percentiles(seq):
    seq = sorted(seq)
    return (
        [round(seq[int(p * (len(seq) - 1))], 2) for p in (0.5, 0.95, 0.99)]
        if seq
        else []
    )


async def trial(n, cycles):
    with tempfile.TemporaryDirectory() as tmp, patch.dict(
        os.environ, KK_MODE="local", KK_W2_LAB="1"
    ):
        path = Path(tmp) / "account.sqlite"
        now = NOW
        db = AccountStats(path, clock=lambda: now)
        seed(db, n)
        sessions = [
            w.write(db, token(i), "sessions", opening(i))["sid"] for i in range(n)
        ]
        app = application(db, Local(), False)
        install(app, Accounts(db, MemoryMail()), "local-lab")
        writes = []
        orig = w.write

        def measure(*args):
            t = time.perf_counter()
            result = orig(*args)
            writes.append(1000 * (time.perf_counter() - t))
            return result

        async with TestClient(TestServer(app)) as client:
            with patch.object(w, "write", measure), db.connect() as keep:

                async def wave(count, concurrency, seq):
                    nonlocal now
                    now = NOW + 60 * (seq + (count - 1) // n)
                    pending = iter(range(count))
                    times = []
                    errors = {}
                    writes.clear()

                    async def worker():
                        for j in pending:
                            i = j % n
                            k = seq + j // n
                            d = batch(
                                sessions[i],
                                k,
                                *[
                                    ((k - 1) * 60 + x, str(100000 + i + x))
                                    for x in range(0, 60, 5)
                                ],
                            )
                            t = time.perf_counter()
                            async with client.post(
                                "/kk/v2/batches",
                                json=d,
                                headers={
                                    "X-KK-Edge": "local-lab",
                                    "X-KK-IP": f"lab-{i}",
                                    "Authorization": "Bearer " + token(i),
                                },
                            ) as r:
                                await r.read()
                                if r.status not in (200, 202):
                                    errors[r.status] = errors.get(r.status, 0) + 1
                            times.append((time.perf_counter() - t) * 1000)

                    t = time.perf_counter()
                    cpu = time.process_time()
                    await asyncio.gather(*(worker() for _ in range(concurrency)))
                    dt = time.perf_counter() - t
                    return dict(
                        requests=count,
                        concurrency=concurrency,
                        queued=max(0, count - concurrency),
                        seconds=round(dt, 3),
                        rps=round(count / dt, 2),
                        ms=percentiles(times),
                        write_ms=percentiles(writes),
                        cpu_pct=round((time.process_time() - cpu) / dt * 100, 1),
                        errors=errors,
                        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        db_bytes=path.stat().st_size,
                        wal_bytes=Path(str(path) + "-wal").stat().st_size,
                        free_bytes=shutil.disk_usage(tmp).free,
                    )

                keep.execute("PRAGMA journal_mode=WAL").fetchone()
                result = dict(profiles=n)
                result["normal"] = await wave(n * cycles, 4, 1)
                result["burst"] = await wave(n * 3, 32, cycles + 1)
                result["overload"] = await wave(n, 80, cycles + 4)
                result["recovery"] = await wave(n, 2, cycles + 5)
                print(json.dumps(result), flush=True)
        keep.close()


async def main():
    for n in (10, 100, 500, 1000):
        await trial(n, int(sys.argv[1]) if len(sys.argv) > 1 else 3)


if __name__ == "__main__":
    asyncio.run(main())
