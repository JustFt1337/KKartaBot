"""W4 read-model proof: no networking, providers, router, mutable cache or persistent player data."""
import base64
import binascii
import hashlib
import json
import re

from contract import FIXTURE, Invalid, Snapshot, lookup, threshold


def _wire(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _version(s):
    # Both page ordering and provenance are bound to an immutable normalized fixture.
    payload = [s.source.id, s.source.category, s.source.unit, s.source.order, s.period,
               s.start, s.end, s.as_of, s.captured_at, s.complete, s.depth,
               [(r.rank, r.player, r.score) for r in s.rows]]
    return hashlib.sha256(_wire(payload)).hexdigest()


def _cursor(version, rank):
    return base64.urlsafe_b64encode(_wire([1, version, rank])).rstrip(b"=").decode("ascii")


def _parse_cursor(token):
    if not (type(token) is str and 0 < len(token) <= 144 and re.fullmatch(r"[a-zA-Z0-9_-]+", token)):
        raise Invalid("invalid cursor")
    try:
        raw = base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True)
        a = json.loads(raw.decode("ascii"))
        if not (type(a) is list and len(a) == 3 and type(a[0]) is int and a[0] == 1
                and type(a[1]) is str and re.fullmatch(r"[0-9a-f]{64}", a[1])
                and type(a[2]) is int and 1 <= a[2] <= 100
                and _cursor(a[1], a[2]) == token):
            raise Invalid("invalid cursor")
        return a[1], a[2]
    except (ValueError, UnicodeError, RecursionError, binascii.Error) as e:
        raise Invalid("invalid cursor") from e


def _unavailable(state):
    # Do NOT expose cached source names, player IDs, counts, cutoff or cursor on loss of rights.
    return dict(schema="kk.w4.read/1", status=state, source=None, period=None,
                as_of=None, captured_at=None, coverage=None, snapshot_version=None,
                rows=None, result=None, next_cursor=None)


def _gate(snapshot, audience, availability, now, max_age):
    if audience not in ("public", "lab"):
        raise Invalid("unknown audience")
    if audience == "public":
        # No verified public provider is implemented. An injected fixture cannot change that.
        return _unavailable("no-public-source"), None
    if availability not in ("available", "unavailable", "withdrawn"):
        raise Invalid("unknown source availability")
    if availability != "available" or snapshot is None:
        return _unavailable("source-unavailable"), None
    if type(snapshot) is not Snapshot or snapshot.source != FIXTURE:
        raise Invalid("validated isolated fixture required")
    if type(now) is not int or type(max_age) is not int or not (1 <= max_age <= 86400):
        raise Invalid("invalid freshness policy")
    if now < snapshot.captured_at:
        return _unavailable("not-yet-available"), None
    if now - snapshot.as_of > max_age:
        # A permitted but stale fixture remains distinguishable from a revoked/unavailable source.
        result = _unavailable("stale")
        result["as_of"] = snapshot.as_of
        return result, None
    version = _version(snapshot)
    result = _unavailable("lab-fixture")
    result.update(source=dict(id=snapshot.source.id, category=snapshot.source.category, unit=snapshot.source.unit,
                              order=snapshot.source.order, mode="synthetic-only"),
                  period=dict(kind=snapshot.period, start=snapshot.start, end=snapshot.end),
                  as_of=snapshot.as_of, captured_at=snapshot.captured_at, snapshot_version=version,
                  coverage=dict(kind="full-prefix" if snapshot.complete else "partial",
                                advertised_depth=snapshot.depth, observed_rows=len(snapshot.rows),
                                cutoff=threshold(snapshot)))
    return result, version


def page(snapshot=None, *, audience="public", availability="unavailable", now, max_age=180, limit=25, cursor=None):
    """Keyset pagination. Re-evaluate source permissions, audience and freshness on EVERY request."""
    out, version = _gate(snapshot, audience, availability, now, max_age)
    if version is None:
        return out
    if type(limit) is not int or not 1 <= limit <= 50:
        raise Invalid("limit must be 1..50")
    after = 0
    if cursor is not None:
        bound, after = _parse_cursor(cursor)
        if bound != version:
            return _unavailable("snapshot-changed")
        if after not in {r.rank for r in snapshot.rows}:
            raise Invalid("cursor rank is not in this snapshot")
    eligible = [r for r in snapshot.rows if r.rank > after]
    chunk = eligible[:limit]
    out["rows"] = [dict(rank=r.rank, player=r.player, score=r.score) for r in chunk]
    out["next_cursor"] = _cursor(version, chunk[-1].rank) if len(eligible) > limit else None
    return out


def search(snapshot=None, *, audience="public", availability="unavailable", now, max_age=180, player):
    """Exact fixture ID only. No account lookup, external username resolution or imputed place."""
    out, version = _gate(snapshot, audience, availability, now, max_age)
    if version is None:
        return out
    if type(player) is not str or re.fullmatch(r"fixture:[a-z0-9_-]{1,48}", player) is None:
        raise Invalid("expected fixture player ID")
    out["result"] = lookup(snapshot,player)
    return out
