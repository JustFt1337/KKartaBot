"""Metadata-only registry and W1 overlay reporting; no actual images are read."""
import json
import tempfile
import unittest
from pathlib import Path
from WebsiteW0.asset_inventory import MANIFESTS, ROOT, crosswalk, report


class AssetInventoryTests(unittest.TestCase):
    def test_exact_pins_totals_and_origin_coverage(self):
        out = report(check=True)
        self.assertTrue(all(v['matches_baseline'] for v in out['manifests'].values()))
        self.assertEqual((out['registry_entries'], out['categories'], out['overlay_pins']), (682, 27, 188))
        self.assertEqual(out['totals']['rights'], {'unverified': 666, 'blocked': 16})
        self.assertEqual(out['totals']['overlay'], {'same_declared_hash': 13, 'different_declared_hash': 163, 'npc_model_variant': 12})
        self.assertNotIn('unclassified', out['totals']['source'])
        for k in ('rights', 'visual', 'alpha', 'source', 'overlay'):
            self.assertEqual(sum(sum(row[k].values()) for row in out['by_category'].values()), sum(out['totals'][k].values()))
        self.assertNotIn('private/', json.dumps(out))
        self.assertNotIn('http', json.dumps(out))

    def test_matching_hash_or_visual_review_never_changes_rights(self):
        row = dict(key='item:sample', sha256='a'*64, rights='unverified', visualStatus='verified', category='Items',
                   source='https://private.invalid/a', alpha=True, availability='acquired-review')
        report = crosswalk({'entries': [row]}, {'item:sample': ['not opened', 'a'*64], 'other': ['not opened', 'b'*64]})
        self.assertEqual(report['totals']['rights'], {'unverified': 1})
        self.assertEqual(report['totals']['overlay'], {'same_declared_hash': 1, 'unmatched': 1})
        self.assertEqual(report['totals']['source'], {'unclassified': 1})
        self.assertNotIn('private.invalid', json.dumps(report))
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            crosswalk({'entries': [row, row]}, {})

    def test_changed_metadata_fails_check_even_for_json_whitespace(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for name in MANIFESTS:
                dest = root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((ROOT / name).read_bytes() + b'\n')
            with self.assertRaisesRegex(ValueError, 'fingerprint changed'):
                report(root, check=True)
            self.assertFalse(any(v['matches_baseline'] for v in report(root)['manifests'].values()))
