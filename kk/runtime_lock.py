"""One-process SQLite ownership lock shared by runtime and restore tooling."""

import os


def acquire_lock(path):
    """Lock *path* exclusively without waiting.

    The returned file object owns the lock until it is closed. POSIX uses
    fcntl.flock; Windows uses a one-byte msvcrt lock. The lock file itself
    contains no data and therefore no secret.
    """
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    stream = os.fdopen(descriptor, "r+b", buffering=0)
    try:
        if os.name == "nt":
            import msvcrt

            if os.fstat(descriptor).st_size == 0:
                stream.write(b"\0")
                stream.flush()
                os.fsync(descriptor)
            stream.seek(0)
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except Exception:
        stream.close()
        raise
    return stream
