"""Prepare only the bot's mounted storage, then exec as an unprivileged user."""
import os
import pwd
import stat
import sys
from pathlib import Path


def prepare_storage(path, uid, gid):
    root = Path("/app/data")
    path = Path(path)
    if not path.is_absolute() or path.parent != root:
        raise SystemExit("Docker KK_DB must be a file directly under /app/data")
    if root.is_symlink() or not root.is_dir():
        raise SystemExit("Expected a real persistent directory /app/data")
    # The host mounts this directory AFTER the Docker image is built.
    # Never recursively chown the host volume or follow symlinks.
    os.chown(root, uid, gid)
    os.chmod(root, 0o700)
    for suffix in ("", "-wal", "-shm", "-journal", ".lock", ".pilot.json", ".edge-secret"):
        file = Path(str(path) + suffix)
        try:
            info = file.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise SystemExit("Unsafe database storage entry")
        os.chown(file, uid, gid, follow_symlinks=False)
        os.chmod(file, 0o600)


def main():
    os.umask(0o077)
    account = pwd.getpwnam("kk")
    if os.geteuid() == 0:
        prepare_storage(os.environ["KK_DB"], account.pw_uid, account.pw_gid)
        os.setgroups([])
        os.setgid(account.pw_gid)
        os.setuid(account.pw_uid)
    elif os.geteuid() != account.pw_uid:
        raise SystemExit("Unexpected container user")
    if not os.access(Path(os.environ["KK_DB"]).parent, os.W_OK | os.X_OK):
        raise SystemExit("Persistent storage /app/data is not writable by kk")
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
