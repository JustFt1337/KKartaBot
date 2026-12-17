"""Bounded, offline W2.5/2.6 soak: 24 fixture-clock hours, 30 min wall (or a smoke)."""

import argparse
import asyncio
import json
import hashlib
import math
import os
import resource
import struct
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
from kk import account_stats, telemetry, telegram_w26
from kk.account_backup import backup, restore
from kk.account_stats import AccountStats
from kk.pipeline import Local
from kk.telegram_w2_schedule import Scheduler, recover, settings
from tests.test_telemetry import NOW, seed, token, opening, batch


class Sink(Local):
    def __init__(self):
        super().__init__()
        self.hour = -1
        self.windows = set()
        self.docs = 0
        self.png_bytes = 0

    async def send(self, chat, result):
        key = self.hour, chat
        assert key not in self.windows and result.png[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", result.png[16:24]) == (2048, 1979)
        assert "Honey" in result.caption
        self.windows.add(key)
        self.png_bytes += len(result.png)
        return await super().send(chat, result)

    async def document(self, chat, name, mime, body):
        assert chat == 103 and set(json.loads(body)) == {
            "schema",
            "received_at",
            "reason",
        }
        self.docs += 1
        return await super().document(chat, name, mime, body)


def check(test, why):
    if not test:
        raise RuntimeError(why)


def emit(**data):
    print(json.dumps(data, separators=(",", ":"), sort_keys=True), flush=True)


def rss_kib():
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    return None


async def run(wall):
    if not __debug__:
        raise RuntimeError("Run without -O: assertions are part of fixture validation")
    fixed = dict(
        KK_MODE="local",
        KK_W2_LAB="1",
        KK_W25_REPORTS="1",
        KK_W26_REPORTS="1",
        KK_BOT_TOKEN="",
        BOT_TOKEN="",
        KK_CLASSIC_ART="",
    )
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    runner_sha256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    wall0, cpu0 = time.monotonic(), time.process_time()
    with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, fixed):
        root = Path(td)
        now = [NOW]
        db = AccountStats(root / "soak.sqlite", clock=lambda: now[0], w25_lab=True)
        seed(db, 4)
        with db.tx() as c:
            c.executemany(
                "INSERT INTO identities VALUES(?,'telegram',?,?)",
                [(f"u{i}", str(100 + i), NOW) for i in range(4)],
            )
            account_stats.configure(
                c,
                "u1",
                "p1",
                NOW,
                upload=False,
                auto=False,
                lang="en",
                quiet=[22 * 60, 6 * 60],
                tz="Europe/Prague",
                visible=["bag"],
            )
        for i, interval in enumerate([1, 1, 3]):
            settings(
                db, 100 + i, f"p{i}", hours=interval, rev=0, consent_rev=1, update_id=i
            )
        telegram_w26.install(db, local_diagnostics=True)
        sink = Sink()
        worker = Scheduler(db, sink)

        def incident(event):
            return telemetry.write(
                db,
                token(3),
                "incidents",
                dict(schema=1, rev=1, id=f"{event:032x}", reason="unknown"),
            )

        for i in range(35):
            incident(1000 + i)
        assert len(db.w26_receipts.items) == 32
        emit(
            type="start",
            head=head,
            runner_sha256=runner_sha256,
            wall_target_seconds=wall,
            fixture_hours=24,
            profiles=4,
            renderer="existing KK Classic PNG",
            transport="Local; no network",
            limits={
                "CPU_seconds": 150,
                "max_file_MiB": 16,
                "max_temp_tree_MiB": 32,
                "RSS_abort_MiB": 768,
            },
        )
        latencies = []
        for i in range(24):
            await asyncio.sleep(max(0, wall0 + i * wall / 24 - time.monotonic()))
            sink.hour = i
            now[0] = NOW + i * 3600
            sessions = [
                telemetry.write(db, token(p), "sessions", opening(i * 4 + p))["sid"]
                for p in range(3)
            ]
            now[0] += 180
            for p, sid in enumerate(sessions):
                data = batch(
                    sid,
                    1,
                    (0, str(1000 + i)),
                    (40, str(400 + i)),
                    (80, None),
                    (120, "0"),
                )
                telemetry.write(db, token(p), "batches", data)
            j = 2000 + i
            incident(j)
            if i == 12:
                # A DB reopen keeps schedule metadata but cannot restore RAM receipts.
                db = AccountStats(db.path, clock=lambda: now[0], w25_lab=True)
                telegram_w26.install(db, local_diagnostics=True)
                worker = Scheduler(db, sink)
                recover(db)
                incident(j)
                assert telegram_w26.latest(db, 103, "p3") is None
            else:
                ref = telegram_w26.latest(db, 103, "p3")["ref"]
                await telegram_w26.Documents(db, sink).send(103, ref, 5000 + i)
                incident(j)  # idempotent retry cannot recreate consumed reference
                assert ref not in db.w26_receipts.items
            local_hour = datetime.fromtimestamp(now[0], ZoneInfo("Europe/Prague")).hour
            expected = {100}
            if 6 <= local_hour < 22:
                expected.add(101)
            if (now[0] // 3600) % 3 == 0:
                expected.add(102)
            for _ in range(8):
                started = time.monotonic()
                worked = await worker.step()
                if not worked:
                    break
                latencies.append((time.monotonic() - started) * 1000)
            else:
                raise RuntimeError("worker did not drain within bounded passes")
            actual = {chat for hour, chat in sink.windows if hour == i}
            check(
                actual == expected,
                f"fixture hour {i}: expected {expected}, got {actual}",
            )
            with db.tx() as c:
                rows = c.execute("SELECT count(*) FROM w25_job").fetchone()[0]
                active = c.execute(
                    "SELECT count(*) FROM w25_job WHERE state IN ('queued','render','sending')"
                ).fetchone()[0]
                assert rows <= 3 and active == 0
                assert c.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            files = sum(f.stat().st_size for f in root.iterdir() if f.is_file())
            check(files < 32 * 1024**2, "temp tree over budget")
            check(
                resource.getrusage(resource.RUSAGE_SELF).ru_maxrss < 768 * 1024,
                "RSS over budget",
            )
            emit(
                type="checkpoint",
                fixture_hour=i + 1,
                wall_seconds=round(time.monotonic() - wall0, 2),
                cpu_seconds=round(time.process_time() - cpu0, 2),
                pngs=len(sink.windows),
                jsons=sink.docs,
                active_jobs=active,
                temp_bytes=files,
                rss_kib=rss_kib(),
                reopened=(i == 12),
            )
        # Restore into a new isolated volume; the running source is never rewritten.
        backup(db.path, root / "backup.sqlite")
        restore(root / "backup.sqlite", root / "restored.sqlite")
        copy = AccountStats(
            root / "restored.sqlite", clock=lambda: now[0], w25_lab=True
        )
        assert (
            settings(copy, 100, "p0")["hours"] == 0
            and settings(db, 100, "p0")["hours"] == 1
        )
        assert not await Scheduler(copy, Sink()).step()
        with db.tx() as c:
            assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not c.execute("PRAGMA foreign_key_check").fetchall()
            assert c.execute("SELECT count(*) FROM w_incident").fetchone()[0] == 59
        assert len(sink.windows) == 48 and sink.docs == 23 and sink.count == 71
        await asyncio.sleep(max(0, wall0 + wall - time.monotonic()))
        l = sorted(latencies)
        emit(
            type="completed",
            head=head,
            runner_sha256=runner_sha256,
            fixture_hours=24,
            wall_seconds=round(time.monotonic() - wall0, 3),
            cpu_seconds=round(time.process_time() - cpu0, 3),
            pngs=48,
            manual_json=23,
            lost_ram_receipt_not_replayed=1,
            initial_receipts_evicted=3,
            original_incidents=59,
            png_bytes=sink.png_bytes,
            sqlite_integrity="ok",
            foreign_key_errors=0,
            restored_subscription=0,
            source_subscription=1,
            rss_end_kib=rss_kib(),
            peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            nonidle_worker_step_ms={
                "p50": round(l[math.ceil(0.5 * len(l)) - 1], 3),
                "p95": round(l[math.ceil(0.95 * len(l)) - 1], 3),
            },
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--smoke",
        action="store_true",
        help="run same logic without pacing; never label as 30 minutes",
    )
    args = ap.parse_args()
    resource.setrlimit(resource.RLIMIT_CPU, (150, 160))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024**2, 16 * 1024**2))

    def deny_network(event, _):
        if event in {"socket.connect", "socket.bind", "socket.getaddrinfo"}:
            raise RuntimeError("offline fixture forbids network")

    sys.addaudithook(deny_network)
    asyncio.run(run(0 if args.smoke else 1800))
