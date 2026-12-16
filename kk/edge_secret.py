"""Private per-database Cloudflare edge credential. Never log the value."""

import os
import re
import secrets
import stat
import tempfile
from pathlib import Path

from .protocol import require


def secret_path(db_path):
    return Path(str(db_path) + ".edge-secret")


def read_saved(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and info.st_uid == os.geteuid() and info.st_mode & 0o077 == 0,
            403, "insecure_edge_secret_file",
        )
        raw = stream.read(128)
    require(re.fullmatch(rb"[A-Za-z0-9_-]{43}\n", raw), 403, "invalid_edge_secret_file")
    return raw.decode("ascii").strip()


def resolve_edge(env, db_path, *, create=False):
    """Call under the database process lock. Manual configuration remains supported."""
    path = secret_path(db_path)
    manual = env.get("KK_EDGE_SECRET")
    if os.path.lexists(path):
        stored = read_saved(path)
        require(not manual or secrets.compare_digest(manual, stored),
                403, "edge_secret_conflict")
        return stored
    if manual:
        return manual
    if env.get("KK_AUTO_EDGE") != "1":
        return None
    require(create and not Path(db_path).exists(), 403, "edge_secret_missing")
    value = secrets.token_urlsafe(32)
    fd, tmp = tempfile.mkstemp(prefix=".edge-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as out:
            out.write(value + "\n")
            out.flush()
            os.fsync(out.fileno())
        # Do not overwrite another credential.
        os.link(tmp, path, follow_symlinks=False)
        os.unlink(tmp)
        dirfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return read_saved(path)
