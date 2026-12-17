"""Direct pixel acceptance: real W2 values survive an unknown activity phase."""

import io
import unittest
from PIL import Image

from kk.telemetry_classic import window
from kk_classic.render import LAYOUT, render
from kk_classic.presentation import caption


def measured_image():
    start = 1_800_000_000
    session = {"sid": "test", "started": start, "base": "100"}
    rows = [
        {
            "sid": "test",
            "at": start + t,
            "honey": None if h is None else str(h),
            "pollen": None if p is None else str(p),
            "capacity": "100",
        }
        for t, h, p in [
            (0, 100, 0),
            (30, 200, 25),
            (60, None, None),
            (90, 250, 75),
            (120, 400, 100),
        ]
    ]
    view = window(rows, session, start, start + 120)
    image = Image.open(io.BytesIO(render(view))).convert("RGB")
    return view, image


def color_count(img, box, kind):
    return sum(
        (
            (b > 95 and b > r + 55 and g > r + 27)
            if kind == "blue"
            else (r > 180 and g > 100 and b < 100)
        )
        for r, g, b in img.crop(box).get_flattened_data()
    )


class MeasuredSeries(unittest.TestCase):
    def test_confirmed_balance_visible_but_gap_and_phase_unknown(self):
        view, img = measured_image()
        self.assertEqual(view["phases"]["unknown"], 120)
        self.assertEqual(view["coverage"], 0.5)
        for lang, measurement, unknown in [
            ("ru", "Покрытие Honey   50%", "Фаза активности неизвестна 02:00"),
            ("en", "Honey coverage   50%", "Activity phase unknown 02:00"),
        ]:
            text = caption(view, lang)
            self.assertIn(measurement, text)
            self.assertIn(unknown, text)
        for typ, plot in [
            ("line_area", (109, 44, 1229, 273)),
            ("window_card", (68, 222, 369, 164)),
        ]:
            widget = next(w for w in LAYOUT["widgets"] if w["type"] == typ)
            x, y, w, h = plot
            x += widget["x"]
            y += widget["y"]

            def section(a, b):
                return (x + int(w * a), y, x + int(w * b), y + h)

            self.assertGreater(color_count(img, section(0.09, 0.16), "blue"), 12, typ)
            self.assertGreater(color_count(img, section(0.82, 0.93), "blue"), 12, typ)
            self.assertEqual(color_count(img, section(0.34, 0.66), "blue"), 0, typ)

    def test_discrete_backpack_zero_and_no_held_value(self):
        _, img = measured_image()
        widget = next(w for w in LAYOUT["widgets"] if w["type"] == "gradient")
        x, y = widget["x"] + 109, widget["y"] + 44
        w, h = 1229, 137
        self.assertGreater(
            color_count(img, (x, y + h - 5, x + 7, y + h), "gold"), 0, "measured zero"
        )
        self.assertGreater(
            color_count(
                img,
                (
                    x + w // 4 - 6,
                    y + h * 3 // 4 - 6,
                    x + w // 4 + 7,
                    y + h * 3 // 4 + 7,
                ),
                "gold",
            ),
            0,
        )
        self.assertEqual(
            color_count(img, (x + int(w * 0.34), y, x + int(w * 0.66), y + h), "gold"),
            0,
            "no interpolation across missing values",
        )


if __name__ == "__main__":
    unittest.main()
