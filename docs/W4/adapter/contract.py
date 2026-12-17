"""W4 offline reference contract. No network, persistence, real players or provider credentials."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re


class Invalid(ValueError):
    """Invalid or unsupported data, never an empty leaderboard."""


def need(condition, reason):
    if not condition:
        raise Invalid(reason)


def shape(value, keys, kind):
    need(type(value) is dict and value.keys() == set(keys.split()), kind)


def number(n, low, high, name):
    need(type(n) is int and low <= n <= high, name)
    return n


def text(s, pattern, name):
    need(type(s) is str and re.fullmatch(pattern, s) is not None, name)
    return s


@dataclass(frozen=True)
class Source:
    id: str
    category: str
    order: str
    unit: str
    reset_hour_utc: int
    # Deliberately no live provider implementation in this reference.


FIXTURE = Source("kk.fixture.v1", "fixture.tokens", "desc", "tokens", 6)
SOURCES = {FIXTURE.id: FIXTURE}
EPOCH_MAX = 4102444799  # compact v1 lab envelope: UTC through 2099


@dataclass(frozen=True)
class Row:
    rank: int
    player: str
    score: str


@dataclass(frozen=True)
class Snapshot:
    source: Source
    period: str
    start: int | None
    end: int | None
    as_of: int
    captured_at: int
    depth: int
    complete: bool
    rows: tuple[Row, ...]


def normalized_window(period, timestamp, reset_hour):
    """Explicit UTC calendar boundary, including leap days and December rollover."""
    if period == "all-time":
        return None, None
    dt = datetime.fromtimestamp(timestamp, timezone.utc) - timedelta(hours=reset_hour)
    d = dt.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "daily":
        end = d + timedelta(days=1)
    else:
        d = d.replace(day=1)
        end = d.replace(year=d.year + (d.month == 12), month=d.month % 12 + 1)
    shift = timedelta(hours=reset_hour)
    return int((d + shift).timestamp()), int((end + shift).timestamp())


def ingest(data):
    """Validate an explicit synthetic snapshot. Unknown sources fail closed."""
    shape(data, "schema source category period start end as_of captured_at depth completeness rows", "envelope")
    number(data["schema"], 1, 1, "schema")
    source = SOURCES.get(text(data["source"], r"[a-z0-9.]{1,63}", "source"))
    need(source == FIXTURE, "source not approved for lab")
    need(data["category"] == source.category, "category not offered by source")
    period = data["period"]
    need(period in ("daily", "monthly", "all-time"), "period")
    when = number(data["as_of"], 86400, EPOCH_MAX, "as_of")
    captured = number(data["captured_at"], when, EPOCH_MAX, "captured_at")
    # Earliest accepted timestamp is 1970-01-02. A source may legitimately finalize later.
    a, b = normalized_window(period, when, source.reset_hour_utc)
    for k, expected in (("start", a), ("end", b)):
        actual = data[k]
        need(type(actual) is type(expected) and actual == expected, "source period boundary")
    depth = number(data["depth"], 1, 100, "depth")
    complete = data["completeness"]
    need(complete in ("full-prefix", "partial"), "completeness")
    raw = data["rows"]
    need(type(raw) is list and len(raw) <= depth, "row count")
    rows = []
    ids = set()
    for item in raw:
        shape(item, "rank player score", "row")
        rank = number(item["rank"], 1, depth, "rank")
        player = text(item["player"], r"fixture:[a-z0-9_-]{1,48}", "fixture player")
        score = text(item["score"], r"(?:0|[1-9][0-9]{0,47})", "exact unsigned score")
        need(player not in ids, "player repeated")
        if rows:
            need(rows[-1].rank < rank, "ordinal rank repeated/out of order")
            need(int(rows[-1].score) >= int(score), "score order")
        ids.add(player)
        rows.append(Row(rank, player, score))
    # Contiguous rank 1..depth only; never infer a complete prefix from row count alone.
    if complete == "full-prefix":
        need([r.rank for r in rows] == list(range(1, depth + 1)), "incomplete prefix")
    return Snapshot(source, period, a, b, when, captured, depth,
                    complete == "full-prefix", tuple(rows))


def lookup(snapshot, player):
    for row in snapshot.rows:
        if row.player == player:
            return {"status": "observed", "rank": row.rank, "score": row.score}
    return {"status": "not-in-covered-prefix" if snapshot.complete else "unknown",
            "rank": None, "score": None}


def compare(older, newer, player):
    """Ranks can be compared within a category and horizon, not across providers/period types."""
    need((older.source, older.period) == (newer.source, newer.period), "incomparable snapshots")
    need(older.as_of < newer.as_of, "unordered snapshots")
    a, b = lookup(older, player), lookup(newer, player)
    movement = (a["rank"] - b["rank"]) if a["rank"] is not None and b["rank"] is not None else None
    return {"old": a, "new": b, "places_gained": movement,
            "same_window": (older.start, older.end) == (newer.start, newer.end)}


def threshold(snapshot):
    """A cutoff applies only to a declared complete ordinal prefix; 0 is a usable score."""
    return snapshot.rows[-1].score if snapshot.complete else None
