"""Pure comparison of two existing W2 latest snapshots. No collector, API, DB, filesystem or history."""
from dataclasses import dataclass
import re


class Incomparable(ValueError):
    """No directional resource inference can be made from these inputs."""


def need(ok, reason):
    if not ok:
        raise Incomparable(reason)


def uint(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def quantity_ok(value):
    # Old JSON numbers stay constrained. New counters travel as decimal strings.
    return uint(value, 2**53-1) or (
        type(value) is str and re.fullmatch(r"0|[1-9][0-9]{0,29}", value) is not None
    )


@dataclass(frozen=True)
class Scope:
    # Opaque application-derived context. Not a substitute for checking ownership/permissions.
    installation: str
    owner: str
    profile: str
    origin: str  # "w2-lab-synthetic" or "w2-owner-read"; neither proves in-game observation


@dataclass(frozen=True)
class Snapshot:
    scope: Scope
    rev: int
    kind: str
    at: int
    sid: str
    expires: int
    items: tuple[tuple[str,int], ...]


def from_page(page, *, scope, kind, now):
    """Select one requested kind in one already-authorized /kk/v2/snapshots response.

    An absent row, including when a cursor exists, is not an observed empty inventory.
    The input is decoded JSON; a byte-level JSON parser must reject duplicate keys.
    """
    need(type(scope) is Scope and scope.origin in ("w2-lab-synthetic","w2-owner-read"), "unsupported origin")
    for s in (scope.installation,scope.owner,scope.profile):
        need(type(s) is str and 0 < len(s) <= 128, "scope binding required")
    need(uint(now, 2**53-1), "UTC seconds required")
    need(kind in ("inventory","collections"), "kind unavailable; Hive is not a W2 snapshot kind")
    need(type(page) is dict and page.keys() == {"rev","rows","next_cursor"}, "invalid page")
    need(uint(page["rev"], 2**31-1), "revision")
    need(page["next_cursor"] is None or uint(page["next_cursor"], 10000000), "cursor")
    rows = page["rows"]
    need(type(rows) is list and len(rows) <= 2, "invalid latest snapshot rows")
    seen = set()
    matched = None
    for row in rows:
        need(type(row) is dict and row.keys() == {"pid","kind","at","sid","items","expires"}, "row schema")
        k = row["kind"]
        need(row["pid"] == scope.profile, "profile mismatch")
        need(k in ("inventory","collections") and k not in seen, "unknown or repeated kind")
        seen.add(k)
        need(type(row["sid"]) is str and re.fullmatch(r"[a-f0-9]{32}", row["sid"]), "sid")
        at, expires = row["at"], row["expires"]
        need(uint(at, 2**53-1) and uint(expires, 2**53-1) and expires > at, "time bounds")
        need(expires > now and at <= now + 120, "row expired or beyond allowed clock skew")
        items = row["items"]
        need(type(items) is dict and len(items) <= 128, "items")
        for key, quantity in items.items():
            need(type(key) is str and re.fullmatch(r"[1-9][0-9]{0,5}",key), "invalid item id")
            need(quantity_ok(quantity), "invalid item quantity")
        if k == kind:
            matched = Snapshot(scope,page["rev"],k,at,row["sid"],expires,
                               tuple((key,int(items[key])) for key in sorted(items,key=int)))
    if matched is None:
        raise Incomparable("no matching observation on this page")
    return matched


def compare(before, after, *, current_scope, current_rev, now):
    """No retained state. Call only while current read access to both inputs is confirmed."""
    need(type(before) is Snapshot and type(after) is Snapshot, "two validated snapshots required")
    need(before.scope == after.scope == current_scope, "different owner, installation, profile or origin")
    need(uint(current_rev,2**31-1) and before.rev == after.rev == current_rev, "revision changed")
    need(before.kind == after.kind, "different kinds")
    need(uint(now,2**53-1) and before.expires > now and after.expires > now, "expires before comparison")
    need(before.at < after.at, "ordered distinct observation times required")
    a,b = dict(before.items), dict(after.items)
    changes = []
    for key in sorted(a.keys() | b.keys(), key=int):
        old,new = a.get(key),b.get(key)
        comparable = old is not None and new is not None
        changes.append(dict(id=key,before=old,after=new,delta=new-old if comparable else None,
                            status=("unchanged" if old == new else "changed") if comparable else
                                   ("not-observed-before" if old is None else "not-observed-after")))
    return dict(schema="kk.w2.snapshot-comparison/1", kind=before.kind, origin=before.scope.origin,
                coverage="explicit-keys-only", before_at=before.at, after_at=after.at,
                same_session=before.sid == after.sid, rows=changes)
