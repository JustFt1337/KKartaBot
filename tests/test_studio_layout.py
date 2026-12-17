from copy import deepcopy
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops
from kk_classic import studio


class Studio(unittest.TestCase):
    def test_roundtrip_exact_default_and_independent_copy(self):
        ref = studio.base()
        result = studio.checked(studio.decode(json.dumps(ref).encode()))
        self.assertEqual(ref, result)
        result["widgets"][0]["x"] += 5
        self.assertNotEqual(ref, result)

    def test_move_hide_show(self):
        ref = studio.base()
        moved = studio.edit(ref, name="Мой макет", moves=["honey:0:1"], hide=["bag"])
        w = {i["id"]:i for i in moved["widgets"]}
        self.assertEqual((w["honey"]["x"],w["honey"]["y"]), (0,1))
        self.assertFalse(w["bag"]["visible"])
        self.assertTrue(studio.edit(moved, show=["bag"])["widgets"][1]["visible"])
        self.assertTrue(ref["widgets"][1]["visible"])

    def test_reject_unsupported_properties(self):
        for mutation in (lambda d:d.update(schema="unknown"),
                         lambda d:d.update(background={"url":"external"}),
                         lambda d:d["style"].update(text="#aaaaaa"),
                         lambda d:d["widgets"][0].update(w=5),
                         lambda d:d["widgets"][0].update(z=8),
                         lambda d:d["widgets"][0].update(source="unbound.series"),
                         lambda d:d["widgets"][0].update(type="unknown"),
                         lambda d:d["widgets"][0].update(x=True),
                         lambda d:d["widgets"][0].update(y=-1),
                         lambda d:d["widgets"][0].update(x=2000),
                         lambda d:d["widgets"][0].update(visible=1),
                         lambda d:d["widgets"][0].update(id="bag"),
                         lambda d:d["widgets"].pop(),
                         lambda d:d.update(name="\u202eabc"),
                         lambda d:d.update(payload={}),
                         lambda d:[w.update(visible=False) for w in d["widgets"]]):
            with self.subTest(mutation=mutation):
                d = deepcopy(studio.base())
                mutation(d)
                with self.assertRaises(studio.DraftError):
                    studio.checked(d)

    def test_bad_edits_and_bounded_json(self):
        for changes in ({"moves":["bag:1:0","bag:1:1"]},{"moves":["bag:1:100000"]},
                        {"hide":["honey"],"show":["honey"]},{"hide":["not_a_widget"]}):
            with self.subTest(changes=changes), self.assertRaises(studio.DraftError):
                studio.edit(studio.base(), **changes)
        for payload in (b"", b"{" * 20000, b'{"a":1,"a":2}', b'{"a":NaN}', b"\xff"):
            with self.subTest(payload=payload[:8]), self.assertRaises(studio.DraftError):
                studio.decode(payload)

    def test_private_art_and_real_data_unavailable(self):
        with patch.dict(os.environ, {"KK_CLASSIC_ART":"unused"}):
            with self.assertRaises(studio.DraftError):
                studio.render_synthetic(studio.base(), "partial")
        with self.assertRaises(studio.DraftError):
            studio.render_synthetic(studio.base(), "profile")

    def test_preview_identical_renderer_and_visible_effect(self):
        from kk_classic.contract import normalize
        from kk_classic.fixture import encode, short
        from kk_classic.presentation import view
        from kk_classic.render import render
        with patch.dict(os.environ, {"KK_CLASSIC_ART":""}):
            expected = render(view(*normalize(encode(short()))))
            actual = studio.render_synthetic(studio.base(), "partial")
            self.assertEqual(expected, actual)
            other = studio.render_synthetic(studio.edit(studio.base(), hide=["bag"]), "partial")
        a, b = Image.open(BytesIO(actual)), Image.open(BytesIO(other))
        self.assertEqual(a.size, (2048,1979))
        x0,y0,x1,y1 = ImageChops.difference(a,b).getbbox()
        self.assertGreaterEqual(x0,40)
        self.assertGreaterEqual(y0,450)
        self.assertLessEqual(x1,40+1395)
        self.assertLessEqual(y1,450+233)

    def test_offline_export_manifest_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {"KK_CLASSIC_ART":""}):
            target = Path(td)/"test"
            manifest = studio.export(target, studio.base(), "partial")
            self.assertTrue(manifest["synthetic"])
            import hashlib
            self.assertEqual(manifest["png_sha256"], hashlib.sha256((target/"synthetic-preview.png").read_bytes()).hexdigest())
            self.assertEqual(manifest, json.loads((target/"manifest.json").read_text()))
            self.assertEqual(studio.base(), studio.read_layout(target/"layout.json"))
            with self.assertRaises(studio.DraftError):
                studio.export(target, studio.base(), "partial")


if __name__ == "__main__":
    unittest.main()
