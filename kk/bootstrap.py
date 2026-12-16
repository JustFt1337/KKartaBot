"""Private, single-profile pilot bootstrap. Not the future Account Service."""
import json
import os
import secrets
import tempfile
import time
from pathlib import Path

from .protocol import require

FIELDS = ("KK_SUBJECT", "KK_PROFILE", "KK_TEST_SECRET", "KK_UNTIL")


def generate_key():
    return "KK-" + secrets.token_urlsafe(32)


def pilot_path(db_path):
    return Path(str(db_path) + ".pilot.json")


def pilot_config(env, db_path, mode, *, create=False, now=None):
    now = int(time.time()) if now is None else now
    manual = [bool(env.get(k)) for k in FIELDS]
    require(not any(manual) or all(manual), 422, "incomplete_pilot_config")
    chat = int(env["KK_TEST_CHAT"])
    require(chat > 0, 422, "invalid_test_chat")
    username = env.get("KK_BOT_USERNAME", "KKarta_app").lower().lstrip("@")
    if all(manual):
        p = dict(subject=env["KK_SUBJECT"], profile=env["KK_PROFILE"],
                 secret=env["KK_TEST_SECRET"], until=int(env["KK_UNTIL"]),
                 chat=chat, username=username)
    else:
        require(mode == "telegram", 422, "manual_local_config_required")
        path = pilot_path(db_path)
        if not path.exists():
            require(create, 422, "pilot_not_initialized")
            # Caller must hold the database process lock. Never silently
            # recreate credentials for an existing database.
            require(not Path(db_path).exists(), 422, "existing_database_requires_config")
            p = dict(subject="owner-" + secrets.token_hex(16),
                     profile="profile-" + secrets.token_hex(16),
                     secret=generate_key(), until=now + 7 * 86400,
                     chat=chat, username=username)
            fd, tmp = tempfile.mkstemp(prefix=".pilot-", dir=path.parent)
            try:
                with os.fdopen(fd, "w") as out:
                    json.dump(p, out)
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(tmp, path)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        require(not path.is_symlink() and path.stat().st_mode & 0o077 == 0,
                403, "insecure_pilot_file")
        with path.open() as src:
            p = json.load(src)
        require(p["chat"] == chat and p["username"] == username,
                403, "pilot_binding_changed")
    require(p["until"] > now, 403, "expired")
    require(p["secret"].startswith(("s1_", "KK-")) and len(p["secret"]) >= 40,
            422, "invalid_pilot_key")
    return p
