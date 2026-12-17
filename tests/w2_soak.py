"""Accelerated session time, real SQLite and PNG rendering. No delivery."""

import json
import resource
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from kk.telemetry_classic import window
from kk_classic.render import render
from tests.test_telemetry import NOW, AccountStats, batch, opening, seed, token, w


def main():
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(1) as renderer:
        now = NOW
        db = AccountStats(Path(tmp) / "soak", clock=lambda: now)
        seed(db, 10)
        ids = [w.write(db, token(i), "sessions", opening(i))["sid"] for i in range(10)]
        started = time.monotonic()
        tasks = []
        latencies = []
        for minute in range(360):
            now += 60
            for i, sid in enumerate(ids):
                samples = [
                    (minute * 60 + x, str(10**18 + i * 10000 + minute - x))
                    for x in range(0, 60, 5)
                ]
                before = time.monotonic()
                ack = w.write(db, token(i), "batches", batch(sid, minute + 1, *samples))
                assert ack["ack"] == minute + 1
                latencies.append(1000 * (time.monotonic() - before))
            if minute % 15 == 0:
                w.clean(db)
            if minute % 60 == 0:
                w.write(
                    db,
                    token(0),
                    "incidents",
                    dict(schema=1, rev=1, id=f"{minute:032x}", reason="unknown"),
                )
                with db.tx() as c:
                    s = dict(
                        c.execute(
                            "SELECT * FROM w_session WHERE sid=?", (ids[0],)
                        ).fetchone()
                    )
                    end = s["last_at"]
                    start = max(NOW, end - 3600)
                    rows = list(
                        map(
                            dict,
                            c.execute(
                                "SELECT * FROM w_point WHERE sid=? AND at BETWEEN ? AND ? ORDER BY at",
                                (ids[0], start, end),
                            ),
                        )
                    )
                tasks.append(renderer.submit(render, window(rows, s, start, end)))
        assert all(t.result().startswith(b"\x89PNG") for t in tasks)
        with db.tx() as c:
            assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert c.execute("SELECT count(*) FROM w_point").fetchone()[0] == 43200
            assert c.execute("SELECT sum(covered) FROM w_hour").fetchone()[0] == 10 * (
                360 * 60 - 5
            )
        now += w.P.detail
        rounds = 1
        while w.clean(db):
            rounds += 1
        with db.tx() as c:
            assert not c.execute("SELECT 1 FROM w_point").fetchone()
            assert c.execute("SELECT count(*) FROM w_hour").fetchone()[0] == 70
        print(
            json.dumps(
                dict(
                    simulated_hours=6,
                    profiles=10,
                    batches=len(latencies),
                    points=43200,
                    incidents=6,
                    pngs=len(tasks),
                    p95_ms=round(sorted(latencies)[3420], 2),
                    cleanup_rounds=rounds,
                    seconds=round(time.monotonic() - started, 2),
                    peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                )
            )
        )


if __name__ == "__main__":
    main()
