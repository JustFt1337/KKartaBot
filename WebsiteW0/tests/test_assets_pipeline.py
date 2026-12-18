import hashlib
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
        stick = next(x for x in e if x["key"] == "npc:Stick Bug")
        self.assertIsNone(stick["assetId"])
        self.assertEqual(stick["auditKey"], "stick-bug.webp")
        self.assertTrue(stick["source"].endswith("/mobs/stick-bug.webp"))
        self.assertEqual(len(e),682)
        self.assertEqual(len({x["key"] for x in e}),682)
        self.assertEqual(len({x["assetId"] for x in e if x["assetId"]}),332)
        self.assertEqual(sum(x["category"]=="Bee Faces" for x in e),46)
        self.assertEqual(sum(x["category"]=="Bee Portraits" for x in e),46)
        self.assertEqual(sum("indexRef" in x for x in e),330)
        self.assertEqual(len({x["sha256"] for x in e}),662)
        self.assertEqual(sum(x["visualStatus"]=="conflict" for x in e),2)
        self.assertTrue(all(x["rights"]!="approved" for x in e))
        self.assertEqual(json.loads((ROOT/"asset-registry.js").read_text().split(" = ",1)[1].strip().rstrip(";")),r)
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
            def bind_source():
                a["sourceSha256"]=hashlib.sha256((source/"test.png").read_bytes()).hexdigest()
                r=json.loads((root/"asset-registry.json").read_text())
                r["entries"][0]["sha256"]=a["sourceSha256"]
                (root/"asset-registry.json").write_text(json.dumps(r))
            bind_source()
            with self.assertRaisesRegex(ValueError,"Empty"):
                build([a],source,root)
            im=Image.open(source/"test.png").copy()
            im.paste("white",(5,5,45,20))
            im.save(source/"test.png")
            with self.assertRaisesRegex(ValueError,"bytes"):
                build([a],source,root)
            bind_source()
            pack=build([a],source,root)
            x=pack[a["key"]]
            self.assertEqual((x["width"],x["height"],x["alpha"]),(64,32,True))
            self.assertTrue((root/x["path"]).is_file())
            with self.assertRaises(ValueError):
                build([a,a],source,root)
            self.assertEqual(pack,build([a],source,root))

if __name__ == "__main__":
    unittest.main()
