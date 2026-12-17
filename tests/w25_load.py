"""Isolated W2.5 dispatch measurements, no network. Run one size per process."""

import argparse
import asyncio
import json
import math
import os
import resource
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from kk import telemetry
from kk.account_stats import AccountStats
from kk.pipeline import Local
from kk.telegram_w2 import build
from kk.telegram_w2_schedule import Scheduler, settings
from kk_classic.preview import Result
from tests.test_telemetry import NOW, seed, token, opening, batch


class Counter(Local):
    def __init__(self):
        super().__init__()
        self.bytes = 0

    async def send(self, chat, result):
        self.bytes += len(result.png or b"")
        return await super().send(chat, result)


async def measure(n, png):
    with tempfile.TemporaryDirectory() as tmp, patch.dict(
        os.environ, {"KK_MODE": "local", "KK_W2_LAB": "1", "KK_W25_REPORTS": "1"}
    ):
        now = [NOW]
        db = AccountStats(
            Path(tmp) / "fixtures.sqlite", clock=lambda: now[0], w25_lab=True
        )
        seed(db, n)
        with db.tx() as c:
            c.executemany(
                "INSERT INTO identities VALUES(?,'telegram',?,?)",
                [(f"u{i}", str(10000 + i), now[0]) for i in range(n)],
            )
        runs = []
        for i in range(n):
            settings(db, 10000 + i, f"p{i}", hours=1, rev=0, consent_rev=1, update_id=i)
            runs.append(telemetry.write(db, token(i), "sessions", opening(i))["sid"])
        now[0] += 60
        for i, sid in enumerate(runs):
            telemetry.write(
                db, token(i), "batches", batch(sid, 1, (0, "12"), (60, "0"))
            )
        # Worst-case synchronized synthetic slots; normal scheduling jitters by pid.
        with db.tx() as c:
            c.execute("UPDATE w25_schedule SET next_at=?", (now[0],))
        sink = Counter()
        worker = Scheduler(
            db,
            sink,
            renderer=(
                build if png else lambda *_: Result("synthetic transport timing", None)
            ),
        )
        keep_wal = db.connect()
        journal_mode = keep_wal.execute("PRAGMA journal_mode").fetchone()[0]
        keep_wal.execute("SELECT count(*) FROM w25_schedule").fetchone()
        try:
            latencies = []
            cpu0, start = time.process_time(), time.perf_counter()
            for _ in range(n):
                t = time.perf_counter()
                if not await worker.step():
                    raise RuntimeError("unexpected idle")
                latencies.append((time.perf_counter() - t) * 1000)
            seconds = time.perf_counter() - start
            cpu = time.process_time() - cpu0
            assert sink.count == n
            latencies.sort()

            def pct(p):
                return round(latencies[max(0, math.ceil(p * n) - 1)], 3)

            def size(p):
                return p.stat().st_size if p.exists() else 0

            return dict(
                profiles=n,
                transport="Local",
                renderer="KK Classic PNG" if png else "stub (not a render benchmark)",
                delivered=sink.count,
                png_bytes=sink.bytes,
                dispatch_s=round(seconds, 3),
                reports_per_s=round(n / seconds, 2),
                step_ms={"p50": pct(0.50), "p95": pct(0.95), "p99": pct(0.99)},
                journal_mode=journal_mode,
                cpu_s=round(cpu, 3),
                peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                sqlite_bytes=size(db.path),
                wal_bytes=size(Path(str(db.path) + "-wal")),
            )
        finally:
            keep_wal.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--profiles", type=int, choices=(10, 100, 500, 1000), default=10
    )
    parser.add_argument(
        "--png", action="store_true", help="Render all reports, limited to 10 profiles"
    )
    a = parser.parse_args()
    if a.png and a.profiles > 10:
        parser.error("Use --png with 10 profiles only")
    print(json.dumps(asyncio.run(measure(a.profiles, a.png))))
