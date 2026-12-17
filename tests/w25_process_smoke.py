"""Start the actual account service on loopback; a synthetic local job and two clean restarts."""

import http.client
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch
from kk import telemetry
from kk.account_stats import AccountStats
from kk.telegram_w2_schedule import settings
from tests.test_telemetry import seed, token, opening, batch


BOOTSTRAP = """
import runpy,sys
def local(event,args):
    if event in ("socket.connect","socket.bind"):
        addr=args[1]
        if not isinstance(addr,tuple) or addr[0] not in ("127.0.0.1","::1"): raise RuntimeError("loopback only")
    if event=="socket.getaddrinfo" and args[0] not in ("127.0.0.1","::1","localhost"):
        raise RuntimeError("external resolution disabled")
sys.addaudithook(local)
runpy.run_module("kk",run_name="__main__")
"""


def wait_for(check, child, limit=15):
    until = time.monotonic() + limit
    while time.monotonic() < until:
        if child.poll() is not None:
            raise RuntimeError(f"server exited before check: {child.returncode}")
        value = check()
        if value:
            return value
        time.sleep(0.05)
    raise RuntimeError("timed out waiting for isolated server")


@contextmanager
def process(path, lab):
    with socket.socket() as chosen:
        chosen.bind(("127.0.0.1", 0))
        port = chosen.getsockname()[1]
    # Do not inherit secret, SMTP, bot, proxy or deployment configuration.
    env = dict(
        PATH=os.defpath,
        PYTHONDONTWRITEBYTECODE="1",
        KK_MODE="local",
        KK_ACCOUNTS="1",
        KK_DB=str(path),
        KK_BIND="127.0.0.1",
        PORT=str(port),
        KK_PUBLIC_ORIGIN="https://karta.example.invalid",
        KK_CLASSIC_ART="",
        KK_EDGE_SECRET="synthetic-loopback-only-not-a-real-secret",
    )
    if lab:
        env.update(KK_W2_LAB="1", KK_W25_REPORTS="1", KK_W26_REPORTS="1")
    child = subprocess.Popen(
        [sys.executable, "-c", BOOTSTRAP],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )

    def health():
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=0.5)
        try:
            conn.request("GET", "/health")
            response = conn.getresponse()
            body = response.read(1024)
            return response.status == 200 and bool(body)
        except (ConnectionError, TimeoutError):
            return False
        finally:
            conn.close()

    try:
        wait_for(health, child)
        yield child
    finally:
        if child.poll() is None:
            child.send_signal(signal.SIGTERM)
        try:
            _, err = child.communicate(timeout=6)
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            raise RuntimeError("graceful SIGTERM join timed out")
        if child.returncode != 0 or "Traceback" in err or "Task was destroyed" in err:
            raise RuntimeError(
                f"local child did not stop cleanly: {child.returncode}, {err[-600:]}"
            )
        with socket.socket() as sock:
            sock.settimeout(0.3)
            assert (
                sock.connect_ex(("127.0.0.1", port)) != 0
            ), "port remained open after child exit"


def rows(path, sql):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as c:
        return c.execute(sql).fetchall()


def main():
    if not __debug__:
        raise RuntimeError("run without -O")
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        default = root / "ordinary.sqlite"
        with process(default, False):
            assert rows(default, "SELECT max(v) FROM schema_versions") == [(7,)]
            assert not rows(
                default, "SELECT name FROM sqlite_master WHERE name='w25_schedule'"
            )
        lab = root / "lab.sqlite"
        now = [int(time.time()) - 80]
        with patch.dict(
            os.environ, {"KK_MODE": "local", "KK_W2_LAB": "1", "KK_W25_REPORTS": "1"}
        ):
            db = AccountStats(lab, clock=lambda: now[0], w25_lab=True)
            seed(db, 1)
            with db.tx() as c:
                c.execute(
                    "INSERT INTO identities VALUES('u0','telegram','101',?)", (now[0],)
                )
            settings(db, 101, "p0", hours=1, rev=0, consent_rev=1, update_id=10)
            sid = telemetry.write(db, token(0), "sessions", opening())["sid"]
            now[0] += 60
            telemetry.write(
                db, token(0), "batches", batch(sid, 1, (0, "12"), (60, "0"))
            )
            with db.tx() as c:
                c.execute("UPDATE w25_schedule SET next_at=?", (now[0],))
        query = "SELECT state,slot,end_at,attempt FROM w25_job"

        def delivered():
            r = rows(lab, query)
            return r if r and r[0][0] == "sent" and r[0][3] == 1 else False

        with process(lab, True) as first:
            sent = wait_for(delivered, first)
            assert rows(lab, "SELECT max(v) FROM schema_versions") == [(8,)]
        with process(lab, True):
            assert rows(lab, query) == sent
            assert rows(lab, "SELECT count(*) FROM w25_schedule WHERE hours=1") == [
                (1,)
            ]
        assert rows(lab, "PRAGMA integrity_check") == [("ok",)]
        assert not rows(lab, "PRAGMA foreign_key_check")
        print(
            json.dumps(
                {
                    "scope": "loopback only; actual kk.__main__; temporary synthetic SQLite; Local, no bot/SMTP",
                    "health_http_200": 3,
                    "clean_SIGTERM_and_port_releases": 3,
                    "default_schema": 7,
                    "lab_schema": 8,
                    "scheduled_job": "PNG accepted by Local",
                    "attempts_after_restart": sent[0][3],
                    "sqlite_integrity": "ok",
                    "wall_s": round(time.monotonic() - start, 3),
                }
            )
        )


if __name__ == "__main__":
    main()
