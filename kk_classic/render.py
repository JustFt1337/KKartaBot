"""KK Classic. Local widget surfaces, independent of collection and transport."""

import io
import json
from pathlib import Path

from PIL import Image, ImageDraw

from .art import BG, DIM, TEXT, font, label, stamp
from .plots import Plot, rate_lines, runs
from .presentation import DASH, clock, compact, elapsed
from .series import BOOST, NEC, PASSIVE, PHASE, ROWS, ceiling

LAYOUT = json.loads(
    Path(__file__).with_name("Classic.layout.json").read_text(encoding="utf8")
)
WIDGETS = {}


def widget(name):
    def register(func):
        WIDGETS[name] = func
        return func

    return register


def title(im, d, name):
    label(d, (im.width // 2, 19), name, 22, TEXT, True, "mm")


def unavailable(im, d, title_text, description):
    """Keep unknown activity distinct from a measured zero in partial reports."""
    cx, cy = im.width // 2, im.height // 2
    label(d, (cx, cy - 10), title_text, 22, TEXT, True, "mm")
    label(d, (cx, cy + 20), description, 16, DIM, False, "mm", im.width - 30)


def ticks(d, start, w, x, right, y, small=False):
    for i in range(7):
        t = start + w * i // 6
        label(
            d,
            (x + (right - x) * i / 6, y),
            clock(t),
            10 if small else 14,
            TEXT,
            True,
            "mm",
        )


def scale(d, x, y, h, lo, hi, small=False):
    for i in range(5):
        val = hi - (hi - lo) * i / 4
        label(
            d,
            (x - 24 if not small else x - 13, y + i * h / 4),
            compact(val, 3 if small else 1),
            10 if small else 14,
            TEXT,
            True,
            "rm",
            53 if small else 80,
        )


def measurement_phases(v):
    # W2 supplies independent balance observations and no phase attribution.
    # None selects Classic's existing neutral measurement line; S1 stays unchanged.
    return None if v.get("unclassified_observations") else v["events"]


@widget("line_area")
def honey(im, d, v):
    title(im, d, "BALANCE Δ/SEC" if v.get("live_report") else "HONEY/SEC")
    values = [float(n) for a, b, n in v["rates"]] + [0]
    lo, hi = min(values), max(values)
    if lo == hi:
        hi += 1
    plot = Plot(im, (109, 44, 1229, 273), v["width"], lo, hi, horizontal=4)
    plot.balance(rate_lines(v["rates"]), measurement_phases(v))
    if v.get("unclassified_observations"):
        label(d, (1328, 20), "MEASURED · PHASE UNKNOWN", 13, DIM, True, "rm")
    plot.finish()
    scale(d, 109, 44, 273, lo, hi)
    ticks(d, v["start"], v["width"], 109, 1338, 351)
    if not v["rates"]:
        label(d, (724, 175), DASH, 22, DIM, True, "mm")


@widget("gradient")
def backpack(im, d, v):
    title(im, d, "BACKPACK")
    if v["partial"] and not v["bag"]:
        unavailable(im, d, "No backpack observations", "Fill percentage is unknown.")
        return
    raw = "markers" in v or v.get("unclassified_observations")
    # Discrete W2 samples have no measured hold interval. Do not join them,
    # extend them into the next second, or hide observed zeros.
    high = (
        max(100, max((n for _, n in v["bag"] if n is not None), default=0))
        if raw
        else 100
    )
    plot = Plot(im, (109, 44, 1229, 137), v["width"], 0, high, horizontal=2)
    if raw:
        plot.observations(v["bag"])
        label(d, (1328, 20), "DISCRETE SAMPLES", 13, DIM, True, "rm")
    else:
        plot.curve(v["bag"])
    plot.finish()
    for i in range(3):
        label(
            d,
            (84, 44 + i * 68),
            compact(high * (2 - i) / 2, 1) + "%",
            14,
            TEXT,
            True,
            "rm",
        )
    ticks(d, v["start"], v["width"], 109, 1338, 213)


def mean(v, key):
    n = v["gather_means"].get(key)
    return DASH if n is None else f"×{n:.3f}"


@widget("tracks")
def tracks(im, d, v):
    title(im, d, "BUFF UPTIME")
    if v["partial"] and not v["tracks"]:
        # Leave other panels and every measured series alone.
        for n, key in enumerate(("boost", "clock", "blessing", "bloat")):
            stamp(im, im.width // 2 + (n - 1.5) * 70, im.height // 2 - 100, key, 44)
        unavailable(im, d, "No buff observations", "Uptime cannot be calculated for this window.")
        return
    for row in ROWS:
        y, h = round(row.offset * 2048 / 6000), round(row.height * 2048 / 6000)
        key = (
            row.key
            if row.key != "passive"
            else next((k for k in PASSIVE if k in v["tracks"]), "passive")
        )
        points = v["tracks"].get(key, [])
        color = PASSIVE.get(key, row.color)
        limit = 10 if key == "boost" else ceiling(key, points)
        d.rectangle((89, y, 1358, y + h - 1), "#1B191B")
        d.line((89, y + h + 3, 1358, y + h + 3), "#48454B")
        plot = Plot(im, (109, y, 1229, h), v["width"], 0, limit)
        if row.kind == "overlay":
            for j, (k, c) in enumerate(BOOST.items()):
                plot.curve(v["tracks"].get(k, []), c)
                label(d, (44, y + 19 - j * 12), mean(v, k), 11, c, True, "mm")
        elif row.kind == "line":
            plot.curve(points, color)
            label(d, (44, y + 11), mean(v, key), 12, color, True, "mm")
        else:
            plot.bars(points, color, row.kind)
        plot.finish()
        if row.kind in ("line", "overlay"):
            label(d, (44, y + 78), "×0–" + str(limit), 15, TEXT, True, "mm")
        if not stamp(im, 44, y + h / 2, key, 38):
            label(d, (44, y + h / 2), key.upper(), 10, DIM, True, "mm", 88)
    ticks(d, v["start"], v["width"], 109, 1338, 1194)


@widget("panel")
def panel(im, d, v):
    pass


def pie(im, d, totals, split, top):
    size = 96
    chart = Image.new("RGB", (size * 3, size * 3), "#2C2A2C")
    pen = ImageDraw.Draw(chart)
    keys = [k for k in PHASE if totals[k] or k in ("gather", "convert", "other")]
    angle = -90
    for i, k in enumerate(keys):
        color = PHASE[k]
        stop = angle + 360 * totals[k] / sum(totals.values())
        if stop > angle:
            pen.pieslice((0, 0, size * 3 - 1, size * 3 - 1), angle, stop, color)
        angle = stop
        y = top + 48 + (i - (len(keys) - 1) / 2) * min(29, 100 / len(keys))
        label(d, (246, y), k.title(), 16, DIM, True, "rm")
        d.rectangle((253, y - 7, 267, y + 7), color)
        label(d, (275, y), duration(totals[k]), 16, TEXT, True, "lm", 86)
        label(d, (388, y), str(split[k]) + "%", 16, TEXT, True, "rm")
    im.paste(chart.resize((size, size), Image.Resampling.LANCZOS), (74, top))


def duration(n):
    return f"{n // 3600:02}:{n // 60 % 60:02}:{n % 60:02}"


def card(im, d, v, session):
    title(
        im,
        d,
        "SESSION" if session else "PARTIAL WINDOW" if v["partial"] else "LAST HOUR",
    )
    net = v["session"]["net"]
    total = None if net is None else int(net)
    average = v["session_hourly"]
    lines = (
        [
            ("Current Honey", compact(v["balance"], 4)),
            ("Session Honey", compact(total, 3)),
            ("Session Time", duration(v["duration"])),
        ]
        if session
        else [
            ("Honey Change", compact(v["net"], 2)),
            ("Hourly Average", compact(average, 2)),
        ]
    )
    for i, (name, value) in enumerate(lines):
        label(d, (218, 50 + 27 * i), name, 21, DIM, True, "rm")
        label(d, (244, 50 + 27 * i), value, 21, TEXT, True, "lm", 216)
    pie(
        im,
        d,
        v["session"]["phase_s"] if session else v["phases"],
        v["session_split"] if session else v["split"],
        136 if session else 108,
    )
    width = 43200 if session else v["width"]
    seq = [(width + t, n) for t, n in v["panel"]] if session else v["honey"]
    values = [n for t, n in seq if n is not None]
    y = 251 if session else 222
    if not values:
        label(d, (234, y + 70), DASH, 22, DIM, True, "mm")
        return
    lo = min(values)
    hi = max(lo + 1, max(values))
    plot = Plot(im, (68, y, 369, 164), width, lo, hi, 6, 4)
    plot.balance(
        runs(seq, 240 if session else 60), None if session else measurement_phases(v)
    )
    plot.finish()
    scale(d, 68, y, 164, lo, hi, True)
    ticks(d, v["start"] + v["width"] - width, width, 68, 437, y + 178, True)


@widget("window_card")
def window_card(im, d, v):
    card(im, d, v, False)


@widget("session_card")
def session_card(im, d, v):
    card(im, d, v, True)


def effect_text(k, n):
    if n is None:
        return DASH
    if k in ("bloat", "tideblessing") and n:
        return f"×{n / 100:.2f}"
    return "×" + str(n)


@widget("effects_card")
def effects(im, d, v):
    title(im, d, "BUFFS")
    for i, k in enumerate(("clock", "blessing", "bloat", "tideblessing", "mondo")):
        x = 55 + i * 89
        n = v["effects"].get(k)
        if not stamp(im, x, 80, k, 75):
            label(
                d,
                (x, 66),
                ["Clock", "Blessing", "Bloat", "Tide", "Mondo"][i],
                15,
                DIM,
                True,
                "mm",
            )
        elif not n:
            im.paste(
                Image.blend(
                    im.crop((x - 37, 43, x + 38, 118)), Image.new("RGB", (75, 75)), 0.43
                ),
                (x - 37, 43),
            )
        text = effect_text(k, n)
        d.text(
            (x + 36, 104),
            text,
            font=font(22 if len(text) < 5 else 19, True),
            anchor="rm",
            fill=TEXT,
            stroke_width=1,
            stroke_fill="black",
        )
    for j, (k, c) in enumerate(NEC.items()):
        x = 51 + j * 91
        n = v["effects"].get(k)
        ring = Image.new("RGB", (240, 240), "#2C2A2C")
        draw = ImageDraw.Draw(ring)
        draw.ellipse((1, 1, 238, 238), outline="#484347", width=32)
        if n:
            draw.arc((1, 1, 238, 238), -90, -90 + 3.6 * n, c, width=32)
        im.paste(ring.resize((80, 80), Image.Resampling.LANCZOS), (x - 40, 134))
        label(
            d, (x, 174), str(n) + "%" if n is not None else DASH, 18, TEXT, True, "mm"
        )
        label(d, (x, 230), k[:3].upper(), 16, c, True, "mm")


@widget("planter_card")
def planters(im, d, v):
    title(im, d, "PLANTERS")
    if v["partial"] and not v["pots"]:
        unavailable(im, d, "No planter observations", "Active slots and timers are unknown.")
        return
    for j, p in v["pots"].items():
        x = 84 + (j - 1) * 150
        kind = ["Petal", "Hydroponic", "HeatTreated", "Pesticide", "Tacky","BlueClay","RedClay","Paper","Plastic","Candy","Ticket","Festive","PlanterOfPlenty"][
            p["type_id"] - 1
        ]
        if not stamp(im, x, 78, kind.lower() + ("" if kind=="PlanterOfPlenty" else "planter"), 75):
            label(d, (x, 78), kind, 17, DIM, True, "mm")
        field = [
            DASH,
            "Dandelion",
            "Pine Tree",
            "Rose",
            "Spider",
            "Pineapple",
            "Sunflower",
        ][p["field_id"] or 0]
        field=p.get("field_name",field).removesuffix(" Field")
        width = font(18, True).getlength(field)
        label(d, (x - 10, 134), field, 18, TEXT, True, "mm")
        stamp(im, x + width / 2 + 3, 134, p["nectar"] or "unknown", 20)
        t = p["remaining_s"]
        timer = duration(t) if t is not None and t >= 3600 else elapsed(t)
        if t is None and p.get("growth") is not None: timer=str(p["growth"])+"%"
        label(d, (x + 9, 155), timer, 16, DIM, True, "mm")
        if t is not None or "growth" not in p:
            stamp(im, x - font(16, True).getlength(timer) / 2 - 3, 155, "timer", 18)


@widget("events_card")
def events(im, d, v):
    title(im, d, "STATS")
    for i, (key, name) in enumerate(
        zip(
            [
                "tickets_net",
                "disconnects",
                "quests",
                "boss",
                "bug",
                "planters",
                "sprouts",
                "vicious",
                "windy",
            ],
            [
                "Tickets (net)",
                "Disconnects",
                "Quests Done",
                "Total Boss Kills",
                "Total Bug Kills",
                "Total Planters",
                "Total Sprouts",
                "Total Vicious Kills",
                "Total Windy Kills",
            ],
        )
    ):
        y = 56 + i * 29
        label(d, (215, y), name, 19, DIM, True, "rm")
        n = v["counters"][key]
        label(d, (241, y), DASH if n is None else str(n), 19, TEXT, True, "lm")
        if n:
            c = "#7DFF46" if n > 0 else "#FF4040"
            a = 1 if n > 0 else -1
            d.polygon([(318, y - a * 7), (310, y + a * 7), (326, y + a * 7)], c)
            label(d, (331, y), abs(n), 15, c, True, "lm")
        elif n == 0:
            label(d, (317, y), DASH, 13, "#928B92", True, "mm")
    label(d, (233, 336), "Konturnaya Karta", 22, TEXT, True, "mm")
    label(
        d,
        (233, 365),
        "KK Classic · measured" if v.get("live_report") else "Synthetic report" if not v["partial"] else "Partial synthetic report",
        17,
        DIM,
        True,
        "mm",
    )
    label(d, (233, 395), v["period"] + "  ·  " + v["date"], 18, "#FECA40", True, "mm")


def render(view, layout=LAYOUT):
    size = layout["canvas"]
    im = Image.new("RGB", (size["width"], size["height"]), BG)
    for item in sorted(layout["widgets"], key=lambda x: x["z"]):
        if not item["visible"]:
            continue
        x, y, w, h = [item[k] for k in ("x", "y", "w", "h")]
        inner = item["z"] >= 4
        tile = Image.new("RGB", (w, h), "#2C2A2C" if inner else "#201E20")
        draw = ImageDraw.Draw(tile)
        WIDGETS[item["type"]](tile, draw, view)
        if item["type"] in ("line_area","gradient") and view.get("markers"):
            bottom=317 if item["type"]=="line_area" else 181
            def xx(t):
                return 109+round(t*1229/view["width"])
            overlay=ImageDraw.Draw(tile,"RGBA")
            last_label=-1
            for a,kind,b in view["markers"]:
                if kind=="unknown_gap":
                    overlay.rectangle((xx(a),44,xx(b),bottom),fill=(238,148,128,45))
                else:
                    color="#72e4b7" if kind=="reconnect" else "#ff9d8b"
                    overlay.line((xx(a),44,xx(a),bottom),color,2)
                    if xx(a)>last_label:
                        text=kind.replace("_"," ").title()
                        x0=min(1210,xx(a)+4)
                        label(draw,(x0,56),text,15,color,True)
                        last_label=x0+font(15,True).getlength(text)
        draw.rounded_rectangle(
            (0, 0, w - 1, h - 1), 7, outline="#353335" if inner else "#282628", width=2
        )
        mask = Image.new("L", (w, h))
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), 7, 255)
        im.paste(tile, (x, y), mask)
    output = io.BytesIO()
    im.save(output, "PNG")
    return output.getvalue()
