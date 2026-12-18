"""Read-only metadata crosswalk. No image inspection, fetching, copying or licensing decisions."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = {
    'WebsiteW0/asset-registry.json': '3fcbfee0ae3ba432c7ac6184b82b8bacd0bf235493171510c6bd728e20917683',
    'WebsiteW1/review-pins.json': 'e4e0da9136ebd35ccd354b8568f7c1f60f0f84ea646611c91c963b671c94fd47',
}


def source_family(source):
    # Summarize known origin labels without printing media URLs, paths or opaque source text.
    for prefix, family in [('jeremy-cdc/', 'Fansite NPC'), ('HivePulse /', 'HivePulse ID catalog'), ('HivePulse inline PNG ', 'HivePulse embedded PNG'),
                           ('BSS Index 2.5.0', 'BSS Index 2.5.0'), ('KKartaBot Classic resource catalog', 'KK Classic'),
                           ('KK release ', 'KK release'), ('https://beeswarmsimulatorwiki.com/wiki/', 'BSS Wiki'),
                           ('IamDanteDev/Bee-Swarm-Simulator-Remake', 'BSS Remake')]:
        if source.startswith(prefix):
            return family
    return 'unclassified'


def crosswalk(registry, pins):
    rows = registry['entries']
    indexed = {r['key']: r for r in rows}
    if len(indexed) != len(rows):
        raise ValueError('Duplicate registry key')
    by_category = defaultdict(lambda: {k: Counter() for k in ('rights', 'visual', 'source', 'alpha', 'overlay')})
    totals = {k: Counter() for k in ('rights', 'visual', 'source', 'alpha', 'overlay', 'availability')}
    for row in rows:
        category = by_category[row['category']]
        for k, v in [('rights', row['rights']), ('visual', row['visualStatus']), ('source', source_family(row['source'])),
                     ('alpha', {True: 'yes', False: 'no'}.get(row.get('alpha'), 'unknown'))]:
            totals[k][v] += 1
            category[k][v] += 1
        totals['availability'][row['availability']] += 1
        if row.get('lowResolution'):
            category['flagged_low_resolution'] = category.get('flagged_low_resolution', 0) + 1
    for key, (_, digest) in pins.items():
        base = key
        if key in indexed:
            kind = 'same_declared_hash' if indexed[key]['sha256'] == digest else 'different_declared_hash'
        elif key.startswith('model:npc:') and key[6:] in indexed:
            base, kind = key[6:], 'npc_model_variant'
        else:
            kind = 'unmatched'
        totals['overlay'][kind] += 1
        if base in indexed:
            by_category[indexed[base]['category']]['overlay'][kind] += 1
    return {'registry_entries': len(rows), 'categories': len(by_category), 'overlay_pins': len(pins),
            'unique_declared_image_hashes': len({r['sha256'] for r in rows}),
            'flagged_low_resolution': sum(bool(r.get('lowResolution')) for r in rows),
            'totals': totals, 'by_category': dict(by_category)}


def report(root=ROOT, check=False):
    parsed, verified = [], {}
    for file, pin in MANIFESTS.items():
        raw = (root / file).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if check and digest != pin:
            raise ValueError(f'Baseline fingerprint changed: {file}; review and rebaseline explicitly')
        verified[file] = {'sha256': digest, 'matches_baseline': digest == pin}
        parsed.append(json.loads(raw))
    return {'manifests': verified, **crosswalk(*parsed)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Require the two exact documented baseline metadata manifests')
    args = parser.parse_args()
    try:
        print(json.dumps(report(check=args.check), ensure_ascii=False, indent=2, sort_keys=True))
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f'{error}\n')
