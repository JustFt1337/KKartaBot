"""Translate one server-selected session window into Classic's normalized view."""

from kk_classic.metrics import PHASES, calculate, ratio, delta
from kk_classic.presentation import view
from .telemetry import number


def window(rows, session, start, end):
    width = end - start
    duration = end - session["started"]
    if not 0 < width <= min(duration, 3600):
        raise ValueError("window")
    honey = []
    bag = []
    for row in rows:
        t = row["at"] - start
        if (
            row["sid"] != session["sid"]
            or not 0 <= t <= width
            or honey
            and t <= honey[-1][0]
        ):
            raise ValueError("session or order")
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
    data = dict(
        width=width,
        start=start,
        duration=duration,
        partial=True,
        # W2 has direct observations but no verified activity-phase channel.
        # Keep true metric gaps while drawing available measurements neutrally.
        unclassified_observations=True,
        honey=honey,
        bag=bag,
        panel=[],
        tracks={},
        events=[dict(at_s=0, phase="unknown")],
        effects={},
        pots={},
        counters=dict.fromkeys(
            "tickets_net disconnects quests boss bug planters sprouts vicious windy".split()
        ),
        session=dict(
            net=str(net) if net is not None else None,
            observed_s=0,
            phase_s={k: duration if k == "unknown" else 0 for k in PHASES},
        ),
    )
    return view(data, calculate(data))
