"""Fingerprint all 48 synthetic documents and measure resident memory for a checkout."""

import asyncio
import hashlib
import importlib.util
import json
import resource
import sys
import threading
from pathlib import Path

# Run in the source checkout to measure; runner lives next to this file.
sys.path.insert(0, str(Path.cwd()))
spec = importlib.util.spec_from_file_location(
    "paced", Path(__file__).with_name("w25_paced_soak.py")
)
paced = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paced)
from kk.telegram_w2 import build

fingerprint = hashlib.sha256()
threads = set()


class Measured(paced.Scheduler):
    def __init__(self, db, sink):
        def measured(*args):
            threads.add(threading.current_thread())
            return build(*args)

        super().__init__(db, sink, renderer=measured)


class Captured(paced.Sink):
    async def send(self, chat, result):
        for part in [
            str(self.hour).encode(),
            str(chat).encode(),
            result.png,
            result.caption.encode(),
        ]:
            fingerprint.update(len(part).to_bytes(4, "big"))
            fingerprint.update(part)
        return await super().send(chat, result)


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (100, 110))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024**2, 16 * 1024**2))

    def deny(event, _):
        if event in {"socket.connect", "socket.bind", "socket.getaddrinfo"}:
            raise RuntimeError("offline fixture forbids network")

    sys.addaudithook(deny)
    paced.Scheduler, paced.Sink = Measured, Captured
    asyncio.run(paced.run(0))
    print(
        json.dumps(
            {
                "type": "fingerprint",
                "sha256_all_48_pngs_captions_and_destinations": fingerprint.hexdigest(),
                "distinct_renderer_threads": len(threads),
                "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            },
            sort_keys=True,
        )
    )
