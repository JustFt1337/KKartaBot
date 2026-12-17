"""Measure the bounded local diagnostic receipt path using only fresh, synthetic rows."""

import asyncio
import json
import math
import os
import resource
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from kk import telemetry, telegram_w26
from kk.account_stats import AccountStats
from kk.pipeline import Local
from tests.test_telemetry import NOW, seed, token


async def run():
    if not __debug__:
        raise RuntimeError("run without -O")
    with tempfile.TemporaryDirectory() as td, patch.dict(
        os.environ,
        dict(
            KK_MODE="local",
            KK_W2_LAB="1",
            KK_W26_REPORTS="1",
            KK_BOT_TOKEN="",
            BOT_TOKEN="",
        ),
    ):
        clock = [NOW]
        db = AccountStats(Path(td) / "test.sqlite", clock=lambda: clock[0])
        seed(db, 64)
        with db.tx() as c:
            c.executemany(
                "INSERT INTO identities VALUES(?,'telegram',?,?)",
                [(f"u{i}", str(1000 + i), NOW) for i in range(64)],
            )
        telegram_w26.install(db, local_diagnostics=True)
        index = telegram_w26.registry(db)

        def body(wave, profile):
            return dict(
                schema=1,
                rev=1,
                id=f"{wave*64+profile:032x}",
                reason=("unknown", "kick", "disconnect")[wave % 3],
            )

        lat = []
        duplicates = 0
        wall, cpu = time.monotonic(), time.process_time()
        for wave in range(40):
            for i in range(64):
                data = body(wave, i)
                a = time.monotonic()
                telemetry.write(db, token(i), "incidents", data)
                lat.append((time.monotonic() - a) * 1000)
                if i % 10 == 0:
                    last = next(reversed(index.items))
                    telemetry.write(db, token(i), "incidents", data)
                    assert next(reversed(index.items)) == last
                    duplicates += 1
        by_profile = Counter(x.pid for x in index.items.values())
        assert (
            len(index.items) == 1024
            and len(by_profile) == 64
            and set(by_profile.values()) == {16}
        )
        with db.tx() as c:
            assert c.execute("SELECT count(*) FROM w_incident").fetchone()[0] == 2560
            assert c.execute("SELECT max(v) FROM schema_versions").fetchone()[0] == 7
        sink = Local()
        documents = telegram_w26.Documents(db, sink)
        doc_lat = []
        for i in range(64):
            start = time.monotonic()
            ref = telegram_w26.latest(db, 1000 + i, f"p{i}")["ref"]
            await documents.send(1000 + i, ref, 5000 + i)
            doc_lat.append((time.monotonic() - start) * 1000)
        assert sink.count == 64 and len(index.items) == 960
        clock[0] += telemetry.P.diagnostics
        assert telegram_w26.latest(db, 1000, "p0") is None
        rounds = 1
        while telemetry.clean(db):
            rounds += 1
        with db.tx() as c:
            assert not c.execute("SELECT 1 FROM w_incident LIMIT 1").fetchone()
            assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not c.execute("PRAGMA foreign_key_check").fetchall()
        assert len(index.items) == 0
        # The wire has no trusted event timestamp and no permanent tombstone:
        # only while the original row exists is its id remembered as a duplicate.
        telemetry.write(db, token(0), "incidents", body(0, 0))
        assert telegram_w26.latest(db, 1000, "p0") is not None

        def p95(seq):
            return round(sorted(seq)[math.ceil(len(seq) * 0.95) - 1], 3)

        return dict(
            scope="temporary SQLite 007, synthetic/Local; no network or production data",
            profiles=64,
            unique_events=2560,
            retransmitted=duplicates,
            peak_live_receipts=1024,
            receipts_per_profile_before_handoff=16,
            unique_manual_json=64,
            receipts_in_memory_before_expiry=960,
            eligible_receipts_after_expiry=0,
            remaining_original_events_after_cleanup=0,
            cleanup_rounds=rounds,
            dedup_after_row_purge="not guaranteed; same id can start a new receipt",
            write_p95_ms=p95(lat),
            manual_json_local_p95_ms=p95(doc_lat),
            wall_seconds=round(time.monotonic() - wall, 3),
            cpu_seconds=round(time.process_time() - cpu, 3),
            peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            integrity="ok",
            foreign_key_errors=0,
        )


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (90, 100))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024**2, 16 * 1024**2))

    def deny(event, _):
        if event in {"socket.connect", "socket.bind", "socket.getaddrinfo"}:
            raise RuntimeError("offline fixture")

    sys.addaudithook(deny)
    print(json.dumps(asyncio.run(run()), indent=2, sort_keys=True))
