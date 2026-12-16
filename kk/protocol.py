"""S1 closed simulator. Accept only exact time-shifted Classic fixtures."""

import json
from decimal import Decimal
from functools import lru_cache

from kk_classic.__main__ import columnar
from kk_classic.contract import normalize, unique
from kk_classic.fixture import encode, example, reference, short
from kk_classic.presentation import caption, view
from kk_classic.preview import Result
from kk_classic.render import LAYOUT, render

SCENES = {"session": example, "reference": reference, "partial": short}
ALERTS = ("bag_full", "planter_ready")
PANELS = {
    "bag": "gradient",
    "buffs": "tracks",
    "effects": "effects_card",
    "planters": "planter_card",
    "stats": "events_card",
    "session": "session_card",
}
DEFAULT = dict(
    upload=False,
    auto=False,
    alerts=[],
    visible=list(PANELS),
    quiet=None,
    tz="UTC",
    lang="ru",
)


class Error(Exception):
    def __init__(self, status, reason):
        self.status = status
        self.reason = reason
        super().__init__(reason)


def require(condition, status=422, reason="invalid"):
    if not condition:
        raise Error(status, reason)


def loads(raw):
    def reject(_):
        raise ValueError()

    return json.loads(
        raw.decode("utf8"),
        parse_float=Decimal,
        object_pairs_hook=unique,
        parse_constant=reject,
    )


def expand(r):
    g = r["graph"]
    for obj, key in [(g, k) for k in ("honey", "bag", "panel12h")] + [
        (b, "samples") for b in g["buffs"]
    ]:
        c = obj[key]
        require(
            set(c) == {"at_s", "value"}
            and type(c["at_s"]) is list
            and type(c["value"]) is list
        )
        obj[key] = [
            dict(at_s=t, value=v) for t, v in zip(c["at_s"], c["value"], strict=True)
        ]
    return r


@lru_cache(maxsize=3)
def base(scene):
    return SCENES[scene]()


def fixture(scene, end, rev):
    r = base(scene).copy()
    for name in ("window_start", "session_start", "observed_at", "window_end"):
        r[name] += end - base(scene)["window_end"]
    r.update(settings_rev=rev, report_id=f"synthetic-{scene}-{end}")
    return r


def wire(scene, end, rev):
    if scene in ALERTS:
        return json.dumps(
            dict(
                kind="alert",
                event=scene,
                observed_at=end,
                settings_rev=rev,
                previous=False,
                current=True,
            ),
            separators=(",", ":"),
        ).encode()
    return encode(dict(columnar(fixture(scene, end, rev)), scene=scene))


def decode(raw):
    try:
        r = loads(raw)
        end, rev = r["observed_at"], r["settings_rev"]
        require(
            type(end) is int and 0 < end < 253402300800 and type(rev) is int and rev > 0
        )
        if r["kind"] == "alert":
            scene = r["event"]
            require(
                scene in ALERTS
                and set(r)
                == {
                    "event",
                    "kind",
                    "previous",
                    "current",
                    "observed_at",
                    "settings_rev",
                }
                and r["previous"] is False
                and r["current"] is True
            )
            return scene, end, rev, None
        scene = r.pop("scene")
        require(scene in SCENES)
        expand(r)
        # Canonical representation also distinguishes booleans from integers.
        expected = fixture(scene, end, rev)
        require(
            encode(r) == encode(expected)
            or (
                r == loads(encode(expected))
                and json.dumps(r, sort_keys=True, default=str)
                == json.dumps(loads(encode(expected)), sort_keys=True, default=str)
            )
        )
        v = view(*normalize(encode(r)))
        s = dict(
            start=v["start"],
            end=end,
            partial=v["partial"],
            phases=v["phases"],
            net=v["net"],
            balance=v["balance"],
            rate=str(v["rate"]) if v["rate"] is not None else None,
            coverage=str(v["coverage"]),
            counters=v["counters"],
        )
        return scene, end, rev, s
    except (
        ArithmeticError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RecursionError,
        OverflowError,
        AttributeError,
    ) as e:
        raise Error(422, "invalid") from e


def text(summary, p):
    from datetime import UTC, datetime

    from kk_classic.metrics import ratio

    s = dict(summary)
    s.update(
        date=datetime.fromtimestamp(s["start"], UTC).strftime("%d.%m.%Y"),
        period="–".join(
            datetime.fromtimestamp(s[k], UTC).strftime("%H:%M:%S")
            for k in ("start", "end")
        )
        + " UTC",
        rate=ratio(s["net"], s["end"] - s["start"]),
        coverage=Decimal(s["coverage"]),
    )
    return "\n".join(
        line
        for line in caption(s, p["lang"]).splitlines()
        if "stats" in p["visible"] or not line.startswith("🎟")
    )


def build(scene, end, rev, p, summary):
    if scene in ALERTS:
        return Result(
            ("ДЕМО · " if p["lang"] == "ru" else "DEMO · ")
            + {
                "bag_full": ("Рюкзак заполнен", "Backpack full"),
                "planter_ready": ("Плантер готов", "Planter ready"),
            }[scene][p["lang"] == "en"],
            None,
        )
    msg = text(summary, p)
    try:
        hidden = {v for k, v in PANELS.items() if k not in p["visible"]}
        layout = dict(
            LAYOUT,
            widgets=[item for item in LAYOUT["widgets"] if item["type"] not in hidden],
        )
        return Result(
            msg, render(view(*normalize(encode(fixture(scene, end, rev)))), layout)
        )
    except Exception:
        return Result(msg, None)
