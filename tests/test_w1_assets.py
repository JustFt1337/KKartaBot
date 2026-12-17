import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ops.check_w1_assets import AuditError, audit


def sha(b):
    return hashlib.sha256(b).hexdigest()


class BuildRightsCheck(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bundle = self.root / "dist"
        for p in (self.bundle, self.root / "WebsiteW1", self.root / "WebsiteW0"):
            p.mkdir()
        (self.bundle / "index.html").write_text("<html lang=ru></html>")
        self.review = b"review fixture, not artwork"
        self.public = b"public fixture, not artwork"
        self.source = b"test source"
        self.entries = {"entries": [{"key":"bee:unit", "sha256":sha(self.source),
                                     "rights":"unverified", "visualStatus":"verified"}]}
        self.record = {"rights":"approved", "visualStatus":"verified", "sourceSha256":sha(self.source),
                       "sha256":sha(self.public), "evidence":"test case", "reviewer":"test"}
        self.pack = {"bee:unit":self.record}
        self.pins = {"demo":["private/sample.png", sha(self.review)]}
        self.manifests()
        patcher = patch("ops.check_w1_assets.BASELINE", set())
        patcher.start()
        self.addCleanup(patcher.stop)

    def manifests(self):
        (self.root / "WebsiteW0" / "asset-registry.json").write_text(json.dumps(self.entries))
        (self.root / "WebsiteW0" / "asset-pack.js").write_text(
            "const kartaAssetPack = Object.freeze(" + json.dumps(self.pack) + ");")
        (self.root / "WebsiteW1" / "review-pins.json").write_text(json.dumps(self.pins))

    def test_packed_file_and_inline(self):
        (self.bundle / "icon.webp").write_bytes(self.public)
        data = base64.b64encode(self.public).decode()
        (self.bundle / "app.js").write_text('const icon="data:image/webp;base64,' + data + '"')
        self.assertEqual(audit(self.root, self.bundle), {"files":3,"image occurrences":2})

    def test_unapproved_inline_and_unknown_file(self):
        for name, content in [("other.webp", self.review),
                              ("other.bin", b"unapproved"),
                              ("app.js", b'"data:image/png;base64,' + base64.b64encode(self.review) + b'"'),
                              ("style.css", b"body{background:url(data:image/svg+xml,%3csvg%3e)}")]:
            with self.subTest(name=name):
                p = self.bundle / name
                p.write_bytes(content)
                with self.assertRaises(AuditError):
                    audit(self.root, self.bundle)
                p.unlink()

    def test_existing_restrictions_override_approval_claim(self):
        for field in ("sha256","sourceSha256"):
            with self.subTest(field=field):
                self.record[field] = sha(self.review)
                if field == "sourceSha256":
                    self.entries["entries"][0]["sha256"] = sha(self.review)
                self.manifests()
                with self.assertRaisesRegex(AuditError, "review-only"):
                    audit(self.root, self.bundle)
                self.record["sha256"] = sha(self.public)
                self.record["sourceSha256"] = self.entries["entries"][0]["sha256"] = sha(self.source)

    def test_source_and_approval_evidence_required(self):
        for mutation in ({"reviewer":""}, {"evidence":""}, {"sourceSha256":sha(b"wrong")},
                         {"rights":"review-only"}, {"visualStatus":"pending"}):
            with self.subTest(mutation=mutation):
                self.pack["bee:unit"] = dict(self.record, **mutation)
                self.manifests()
                with self.assertRaises(AuditError):
                    audit(self.root, self.bundle)

    def test_blocked_conflict_and_private_path(self):
        for prop, value in (("rights","blocked"),("visualStatus","conflict")):
            with self.subTest(prop=prop):
                original = self.entries["entries"][0][prop]
                self.entries["entries"][0][prop] = value
                self.manifests()
                with self.assertRaisesRegex(AuditError,"blocked asset"):
                    audit(self.root, self.bundle)
                self.entries["entries"][0][prop] = original
        self.manifests()
        (self.bundle / "private").mkdir()
        with self.assertRaisesRegex(AuditError,"private path"):
            audit(self.root, self.bundle)

    def test_missing_bundle_and_symlinks(self):
        with self.assertRaisesRegex(AuditError,"invalid bundle"):
            audit(self.root,self.root/"absent")
        (self.bundle/"linked.js").symlink_to(self.root/"WebsiteW1"/"review-pins.json")
        with self.assertRaisesRegex(AuditError,"symlink"):
            audit(self.root,self.bundle)


if __name__ == "__main__":
    unittest.main()
