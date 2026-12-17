import json
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assets_pipeline import build

class AssetTests(unittest.TestCase):
    def test_metadata(self):
        r=json.loads((ROOT/"asset-registry.json").read_text())
        e=r["entries"]
        self.assertEqual(len(e),310)
        self.assertEqual(len({x["key"] for x in e}),310)
        self.assertEqual(len({x["assetId"] for x in e}),308)
        self.assertEqual(sum(x["category"]=="Bee Faces" for x in e),46)
        self.assertEqual(sum(x["category"]=="Bee Portraits" for x in e),46)
        self.assertTrue(all(x["visualStatus"]=="unreviewed" for x in e))
    def test_approval_and_transparency(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"asset-registry.json").write_bytes((ROOT/"asset-registry.json").read_bytes())
            source=root/"source"
            source.mkdir()
            Image.new("RGBA",(64,32),(255,255,255,0)).save(source/"test.png")
            a=dict(key="bee:Basic Bee",file="test.png",rights="approved",visualStatus="verified",evidence="synthetic test only",reviewer="test")
            with self.assertRaises(ValueError):
                build([{**a,"rights":"unknown"}],source,root)
            with self.assertRaises(ValueError):
                build([{**a,"file":"../asset-registry.json"}],source,root)
            pack=build([a],source,root)
            x=pack[a["key"]]
            self.assertEqual((x["width"],x["height"],x["alpha"]),(64,32,True))
            self.assertTrue((root/x["path"]).is_file())
            with self.assertRaises(ValueError):
                build([a,a],source,root)
            self.assertEqual(pack,build([a],source,root))

if __name__ == "__main__":
    unittest.main()
