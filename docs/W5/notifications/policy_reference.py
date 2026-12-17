"""Offline W5 decision examples; no producer, DB, subscriber, sender or credentials."""
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
import json
from zoneinfo import ZoneInfo

from kk.storage import quiet


# Only verified server-side evidence may populate these capabilities. This decision
# is not authentication; even a previously positive result is not send authorization.
REQUIRED = {
    "stats.hourly": frozenset({"stats", "history"}),
    "diagnostics.incident": frozenset({"diagnostics"}),
    "rank.watched": frozenset({"source-redistribution", "watch"}),
    "config.watched": frozenset({"config-read", "watch"}),
}
PRIORITY = {"diagnostics.incident":0, "config.watched":1, "rank.watched":2, "stats.hourly":3}
TERMINAL = frozenset({"sent", "unknown", "failed", "expired", "revoked"})


def delivery_key(*, owner, profile, category, event, channel):
    """Stable logical key. Revisions and attempts are guards, never new delivery IDs."""
    if category not in REQUIRED or channel not in {"website-inbox", "telegram"}:
        raise ValueError("unrecognized category/channel")
    parts = [owner, profile, category, event, channel]
    if not all(type(p) is str and 0 < len(p) <= 128 for p in parts):
        raise ValueError("bounded opaque server identifiers required")
    return sha256(json.dumps(parts, ensure_ascii=True, separators=(",",":")).encode("ascii")).hexdigest()


def decide(*, category, channel, mode, owner_profile_verified, valid_revisions,
           binding_verified, evidence, subscribed, available, now, preferences):
    """Internal recommendation for a single authorized recipient; never sends or stores."""
    if category not in REQUIRED or channel not in {"website-inbox", "telegram"}:
        return "deny"
    if not all(type(v) is bool for v in (owner_profile_verified, valid_revisions, binding_verified, subscribed, available)):
        return "deny"
    if type(evidence) not in (set, frozenset) or not available:
        return "deny"
    if not (owner_profile_verified and valid_revisions and REQUIRED[category] <= evidence and subscribed):
        return "deny"
    if channel == "website-inbox":
        return "passive-entry" if mode == "passive" else "deny"
    if not binding_verified or not available:
        return "deny"
    if mode == "manual":  # An explicit, fresh W2.5 report action only.
        return "manual-candidate" if category == "stats.hourly" else "deny"
    if mode not in {"scheduled", "digest"}:
        return "deny"
    if quiet(preferences, now):
        return "skip-quiet-window"
    return "digest-candidate" if mode == "digest" else "scheduled-candidate"


def digest_instant(day, minute, tzname):
    """Resolve today's requested local minute against UTC, never an imaginary local instant.

    On a fold: first real occurrence. On a gap: first existing minute after requested
    wall time on the same local date. A fully skipped date yields no occurrence.
    """
    if type(day) is not date or type(minute) is not int or not 0 <= minute < 1440:
        raise ValueError("civil date and minute 0..1439 required")
    zone = ZoneInfo(tzname)
    origin = datetime.combine(day, time())
    for i in range(minute, 1440):
        local = origin + timedelta(minutes=i)
        candidates = set()
        for fold in (0, 1):
            instant = local.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
            if instant.astimezone(zone).replace(tzinfo=None) == local:
                candidates.add(int(instant.timestamp()))
        if candidates:
            return min(candidates)
    return None


def digest_order(items, max_items=8):
    """Per already-authorized owner+profile+day bucket. No payload, retries or spill to a second push."""
    if type(max_items) is not int or not 1 <= max_items <= 32 or len(items) > 1024:
        raise ValueError("digest limit")
    unique = {}
    for category, event, occurred_at in items:
        if category not in REQUIRED or type(occurred_at) is not int or type(event) is not str or not (0 < len(event) <= 128):
            raise ValueError("invalid digest reference")
        key = (category,event)
        if key in unique and unique[key] != occurred_at:
            raise ValueError("conflicting duplicate event time")
        unique[key] = occurred_at
    ordered = sorted(unique, key=lambda x:(PRIORITY[x[0]], unique[x], x[1]))
    return ordered[:max_items], max(0, len(ordered)-max_items)


def after_attempt(*, outcome, attempts, now, expires, retry_after=None):
    """W2.5-compatible result classification, not a transport retry loop."""
    if any(type(n) is not int for n in (attempts,now,expires)) or attempts < 1:
        raise ValueError("invalid delivery attempt")
    if outcome == "confirmed":
        return "sent", None
    if outcome in {"lost-response","recovered-sending"}:
        return "unknown", None
    if outcome == "forbidden":
        return "revoked", None
    if outcome == "rejected":
        return "failed", None
    if outcome == "explicit-429":
        if type(retry_after) is not int or retry_after < 1:
            raise ValueError("positive retry_after required")
        if now + retry_after >= expires:
            return "expired", None
        return ("retry", now + retry_after) if attempts < 3 else ("failed", None)
    raise ValueError("explicit delivery verdict required")
