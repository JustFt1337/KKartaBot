"""Translate one server-selected session window into Classic's normalized view."""

import json
from kk_classic.metrics import PHASES, calculate, ratio, delta
from kk_classic.presentation import view
from .telemetry import number
from .graph import split_edge


def window(rows, session, start, end):
    width = end - start
    duration = end - session["started"]
    if not 0 < width <= min(duration, 172800):
        raise ValueError("window")
    honey = []
    bag = []
    markers = []
    prior = None
    tracks = {}
    phases = {0: "unknown"}
    for row in rows:
        t = row["at"] - start
        if (
            row["sid"] != session["sid"]
            or not 0 <= t <= width
            or honey
            and t <= honey[-1][0]
        ):
            raise ValueError("session or order")
        kind = dict(row).get("kind")
        if honey and (t - honey[-1][0] > 60 or split_edge(prior, kind)):
            phases[honey[-1][0]] = "unknown"
            markers.append((honey[-1][0], "unknown_gap", t))
            honey.append((t, None))
        if kind:
            markers.append((t, kind, t))
        if t < width:
            phases[t] = dict(row).get("phase") or "unknown"
            for key, level in json.loads(dict(row).get("buffs") or "{}").items():
                tracks.setdefault(key, []).append((t, level))
        prior = kind
        honey.append((t, number(row["honey"])))
        pollen, capacity = number(row["pollen"]), number(row["capacity"])
        if t < width:
            bag.append(
                (
                    t,
                    (
                        None
                        if pollen is None or not capacity
                        else int(ratio(100 * pollen, capacity))
                    ),
                )
            )
    net = delta(session["base"], dict(honey).get(width))
    state = dict(session).get("overview", {})
    pots = {}
    for i, p in enumerate(state.get("planters", []), 1):
        key = p["name"].lower().replace(" ", "").removesuffix("planter")
        names = [
            "petal",
            "hydroponic",
            "heattreated",
            "pesticide",
            "tacky",
            "blueclay",
            "redclay",
            "paper",
            "plastic",
            "candy",
            "ticket",
            "festive",
            "planterofplenty",
        ]
        if key in names:
            pots[i] = dict(
                type_id=names.index(key) + 1,
                field_id=None,
                field_name=p["field"],
                nectar=p.get("nectar", "").lower(),
                remaining_s=None,
                growth=p.get("growth"),
            )
    events = []
    for at, phase in phases.items():
        if not events or events[-1]["phase"] != phase:
            events.append(dict(at_s=at, phase=phase))
    data = dict(
        markers=markers,
        width=width,
        start=start,
        duration=duration,
        partial=True,
        # Earlier clients may only have direct balance observations.
        # Keep true metric gaps while drawing available measurements neutrally.
        unclassified_observations=not any(p != "unknown" for p in phases.values()),
        honey=honey,
        bag=bag,
        panel=[(t - width, v) for t, v in honey if t >= width - 43200],
        tracks=tracks,
        events=events,
        effects={k.lower(): round(v / 864) for k, v in state.get("nectar", {}).items()},
        pots=pots,
        counters=dict.fromkeys(
            "tickets_net disconnects quests boss bug planters sprouts vicious windy".split()
        ),
        session=dict(
            net=str(net) if net is not None else None,
            observed_s=0,
            phase_s={k: duration if k == "unknown" else 0 for k in PHASES},
        ),
    )
    disconnects = sum(kind == "disconnect" for _, kind, _ in markers)
    if disconnects:
        data["counters"]["disconnects"] = disconnects
    metrics = calculate(data)
    if start == session["started"]:
        data["session"]["phase_s"] = metrics["phases"]
    return view(data, metrics)
