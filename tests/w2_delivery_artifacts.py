"""Generate review artifacts from a fresh synthetic W2 account; no network or private art."""

import argparse
import asyncio
import hashlib
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from kk import telemetry, telegram_w26
from kk.account_stats import AccountStats
from kk.pipeline import Local
from kk.telegram_w2 import ManualReports
from tests.test_telemetry import NOW, seed, token, opening


class Capture(Local):
    async def send(self, chat, result):
        self.png = result.png
        self.caption = result.caption
        return await super().send(chat, result)

    async def document(self, chat, name, mime, body):
        self.json = body
        return await super().document(chat, name, mime, body)


async def create(destination):
    with tempfile.TemporaryDirectory() as tmp, patch.dict(
        os.environ,
        {
            "KK_MODE": "local",
            "KK_W2_LAB": "1",
            "KK_W25_REPORTS": "1",
            "KK_W26_REPORTS": "1",
            "KK_CLASSIC_ART": "",
            "KK_BOT_TOKEN": "",
            "BOT_TOKEN": "",
        },
    ):
        clock = [NOW]
        db = AccountStats(Path(tmp) / "fixtures.sqlite", clock=lambda: clock[0])
        seed(db, 1)
        telegram_w26.install(db, local_diagnostics=True)
        with db.tx() as c:
            c.execute("INSERT INTO identities VALUES('u0','telegram','101',?)", (NOW,))
        sid = telemetry.write(db, token(0), "sessions", opening())["sid"]
        for i in range(61):
            t = i * 60
            clock[0] = NOW + t
            h = 10**9 + i * (100_000 + 37500 * (i % 3)) - (3_000_000 if i >= 40 else 0)
            point = dict(
                t=t,
                honey=None if 17 <= i <= 23 else str(h),
                pollen=str(((i * 17) % 101) * 10000),
                capacity="1000000",
            )
            telemetry.write(
                db,
                token(0),
                "batches",
                dict(schema=1, rev=1, sid=sid, seq=i + 1, points=[point]),
            )
        local = Capture()
        await ManualReports(db, local).send(101, "p0", 1, 101)
        telemetry.write(
            db,
            token(0),
            "incidents",
            dict(schema=1, rev=1, id="e" * 32, reason="unknown"),
        )
        peek = telegram_w26.latest(db, 101, "p0")
        await telegram_w26.Documents(db, local).send(101, peek["ref"], 102)
        assert local.count == 2 and local.png.startswith(b"\x89PNG")
        payloads = {
            "KK-Classic-lab.png": local.png,
            "KK-Classic-caption.ru.txt": (local.caption + "\n").encode(),
            "KK-Disconnect.json": local.json,
        }
        manifest = {
            "source": "fresh synthetic SQLite via W2 ingestion; Local transport, no network",
            "private_game_art_used": False,
            "files": {},
        }
        destination.mkdir(parents=True, exist_ok=False)
        for name, blob in payloads.items():
            (destination / name).write_bytes(blob)
            manifest["files"][name] = {
                "bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest(),
            }
        (destination / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "destination", type=Path, help="New directory for an isolated test artifact set"
    )
    asyncio.run(create(p.parse_args().destination))
