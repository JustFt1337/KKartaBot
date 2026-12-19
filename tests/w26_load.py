"""Accelerated local SQLite exercise. No external requests."""

from tests.test_telemetry import NOW, seed, opening, batch, token, AccountStats, w
from tempfile import TemporaryDirectory
from pathlib import Path
import time, statistics


def run(n, rounds=60):
    with TemporaryDirectory() as tmp:
        now = NOW
        db = AccountStats(Path(tmp) / "test.sqlite", clock=lambda: now)
        seed(db, n)
        ids = [w.write(db, token(i), "sessions", opening(i))["sid"] for i in range(n)]
        times = []
        for r in range(rounds):
            now += 60
            if r in (3, 4):
                continue
            for k in (range(3, 6) if r == 5 else [r]):
                for i, sid in enumerate(ids):
                    d = batch(
                        sid,
                        k + 1,
                        *[
                            (k * 60 + j, str(10**25 + i + k * 60 + j))
                            for j in range(0, 60, 5)
                        ]
                    )
                    start = time.perf_counter()
                    assert w.write(db, token(i), "batches", d)["ack"] == k + 1
                    times.append((time.perf_counter() - start) * 1000)
                    if k == 5:
                        assert w.write(db, token(i), "batches", d)["duplicate"]
            if r in (5, 29, 59):
                print(n, r, round(sum(times) / 1000, 2), flush=True)
        with db.tx() as c:
            assert (
                c.execute("SELECT COUNT(*) FROM w_point").fetchone()[0]
                == n * 12 * rounds
            )
            assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        print(
            n,
            len(times),
            round(statistics.quantiles(times, n=100)[94], 3),
            round(1000 / statistics.mean(times), 1),
            db.path.stat().st_size,
            flush=True,
        )


if __name__ == "__main__":
    for n in (10, 100, 500, 1000):
        run(n)
