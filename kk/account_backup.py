"""Consistent SQLite backup and offline restore for the account database.

The account database contains account identity, license, profile, device hash,
badge and audit data. Edge secrets, SMTP credentials and owner TOTP seeds are
environment/files outside the database and are intentionally not copied here.
"""

import argparse
import hashlib
import hmac
import json
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from .runtime_lock import acquire_lock
from .storage import digest

SUPPORTED = (2, 3, 4, 5, 6, 7, 8)
W25_TABLES = ("w25_schedule", "w25_job")
W2_TABLES = (
    "w_pair", "w_scope", "w_consent", "w_session", "w_batch",
    "w_point", "w_latest", "w_hour", "w_incident", "w_snapshot",
)
TABLES = (
    "users",
    "identities",
    "credentials",
    "web_sessions",
    "challenges",
    "licenses",
    "profiles",
    "devices",
    "badges",
    "license_keys",
    "activations",
    "audit",
    "jobs",
    "latest",
    "seen",
    "pilot",
    "admin_requests",
    "initialization",
    "appearance",
)


def _uri(path, mode):
    return Path(path).resolve().as_uri() + "?mode=" + mode


def _exists(c, name):
    return c.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()


def _inspect(path, *, hash_file=False):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("backup_not_regular_file")
    with closing(sqlite3.connect(_uri(path, "ro"), uri=True)) as c:
        if not _exists(c, "schema_versions"):
            raise ValueError("backup_not_account_database")
        version = c.execute("PRAGMA user_version").fetchone()[0]
        if version != 1:
            raise ValueError("backup_user_version")
        integrity = [row[0] for row in c.execute("PRAGMA integrity_check")]
        if integrity != ["ok"]:
            raise ValueError("backup_integrity")
        if c.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("backup_foreign_keys")
        versions = c.execute(
            "SELECT v,checksum FROM schema_versions ORDER BY v"
        ).fetchall()
        present = [int(v) for v, _ in versions]
        if not present or any(v not in SUPPORTED for v in present):
            raise ValueError("backup_schema_unsupported")
        if present != list(range(2, max(present) + 1)):
            raise ValueError("backup_schema_gap")
        for v, checksum in versions:
            body = (
                Path(__file__)
                .with_name(f"{int(v):03}.sql")
                .read_text(encoding="utf-8")
                .encode()
            )
            if not hmac.compare_digest(checksum, digest(body)):
                raise ValueError("backup_schema_checksum")
        counts = {
            name: c.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
            for name in TABLES + W2_TABLES + W25_TABLES
            if _exists(c, name)
        }
    if 7 in present and not set(W2_TABLES) <= counts.keys():
        raise ValueError("backup_w2_incomplete")
    if 8 in present and not set(W25_TABLES) <= counts.keys():
        raise ValueError("backup_w25_incomplete")
    info = {
        "schema_versions": present,
        "tables": counts,
        "bytes": path.stat().st_size,
    }
    if hash_file:
        h = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(chunk)
        info["sha256"] = h.hexdigest()
    return info


def verify(path):
    return _inspect(path, hash_file=True)


def _fsync_directory(path):
    if os.name == "nt":
        return
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _copy(source, destination):
    with closing(sqlite3.connect(_uri(source, "ro"), uri=True)) as src:
        with closing(sqlite3.connect(destination)) as dst:
            src.backup(dst)
            # A backup must be a single portable file, not a WAL pair.
            dst.execute("PRAGMA journal_mode=DELETE")
            dst.commit()


def backup(source, destination):
    source = Path(source).resolve()
    destination = Path(destination).resolve()
    if not source.is_file():
        raise ValueError("source_missing")
    if destination.exists() or destination.is_symlink():
        raise ValueError("destination_exists")
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor = os.open(
        destination,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    os.close(descriptor)
    try:
        _copy(source, destination)
        os.chmod(destination, 0o600)
        with destination.open("r+b") as stream:
            os.fsync(stream.fileno())
        _fsync_directory(destination.parent)
        info = verify(destination)
    except Exception:
        for suffix in ("", "-wal", "-shm", "-journal"):
            candidate = Path(str(destination) + suffix)
            try:
                candidate.unlink()
            except FileNotFoundError:
                pass
        raise
    info["source"] = str(source)
    info["destination"] = str(destination)
    return info


def restore(backup_path, target):
    backup_path = Path(backup_path).resolve()
    target = Path(target).resolve()
    if backup_path == target:
        raise ValueError("same_file")
    verify(backup_path)
    if target.is_symlink():
        raise ValueError("target_symlink")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # The runtime holds this exact lock for the lifetime of the process. It is
    # also the guard against restoring under a running simulator.
    lock = acquire_lock(str(target) + ".lock")
    temp = None
    try:
        old_stat = target.stat() if target.exists() else None
        fd, temp_name = tempfile.mkstemp(
            prefix=".kk-restore-", suffix=".sqlite", dir=target.parent
        )
        os.close(fd)
        temp = Path(temp_name)
        _copy(backup_path, temp)
        os.chmod(temp, 0o600)
        image = verify(temp)
        # Replaying a restored outbox could resend an old report to an identity
        # revoked since backup. Restore never re-enables W2.5 delivery. The
        # backup remains untouched; require fresh enrollment after reconciliation.
        if 8 in image["schema_versions"]:
            with closing(sqlite3.connect(temp)) as c:
                c.execute("PRAGMA foreign_keys=ON")
                c.execute("DELETE FROM w25_schedule")
                c.commit()
            verify(temp)
        if old_stat is not None and hasattr(os, "chown"):
            try:
                os.chown(temp, old_stat.st_uid, old_stat.st_gid)
            except PermissionError:
                pass
        with temp.open("r+b") as stream:
            os.fsync(stream.fileno())
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = Path(str(target) + suffix)
            if sidecar.exists() or sidecar.is_symlink():
                sidecar.unlink()
        os.replace(temp, target)
        temp = None
        _fsync_directory(target.parent)
        result = verify(target)
        result["target"] = str(target)
        return result
    finally:
        if temp is not None:
            for suffix in ("", "-wal", "-shm", "-journal"):
                candidate = Path(str(temp) + suffix)
                try:
                    candidate.unlink()
                except FileNotFoundError:
                    pass
        lock.close()


def _path_from_args(args, *, restore_target=False):
    if restore_target:
        value = args.database or os.getenv("KK_DB")
        if not value:
            raise ValueError("KK_DB_or_database_required")
        return value
    if args.database:
        return args.database
    value = os.getenv("KK_DB")
    if not value:
        raise ValueError("KK_DB_or_database_required")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Back up, verify or restore the Karta account SQLite database"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("backup", "verify", "restore"):
        command = sub.add_parser(name)
        command.add_argument("path", type=Path)
        if name != "verify":
            command.add_argument(
                "--database",
                help="account database (default: KK_DB environment)",
            )
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        if args.command == "backup":
            result = backup(_path_from_args(args), args.path)
        elif args.command == "verify":
            result = verify(args.path)
        else:
            result = restore(args.path, _path_from_args(args, restore_target=True))
    except Exception as exc:  # operator-facing command; never prints DB rows
        print(
            f"account-backup: {type(exc).__name__}: {str(exc)[:300]}",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
