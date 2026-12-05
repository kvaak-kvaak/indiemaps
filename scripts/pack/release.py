#!/usr/bin/env python3
"""Assemble a GitHub release from built packs: flatten <slug>.json assets.

  python3 release.py --tag pois-2026-Q4 --out dist/
  python3 release.py --tag pois-2026-Q4 --out dist/ --base-manifest <url|path>
  python3 release.py --tag pois-2027-Q1 --base-manifest prev/manifest.json \\
      --base-assets prev --exclude skip.txt

--base-manifest unions with an already-published manifest (e.g. the current
release's manifest.json), so a single-area re-dispatch refreshes its own
packs without orphaning the others. New entries win per pack id; slugs are
area-derived and stable, so untouched packs keep resolving to their assets.
--exclude holds pack ids at their previous vintage; --base-assets copies
those previous assets into a new quarter's tag.
"""
import argparse, json, shutil, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKS = ROOT / 'packs'


def load_base(spec):
    try:
        if spec.startswith(('http://', 'https://')):
            req = urllib.request.Request(spec, headers={'User-Agent': 'indiemaps-release/0.1'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        return json.load(open(spec))
    except Exception as e:
        print(f'base manifest unavailable ({e}) — assembling from local packs only')
        return {'packs': []}


def fold_asset(name):
    return name.translate(str.maketrans('äöåÄÖÅ', 'aoaAOA'))


def find_base_asset(dir_path, entry):
    name = entry.get('file') or (entry['id'].replace('/', '-') + '.json')
    for candidate in (name, fold_asset(name)):
        path = Path(dir_path) / Path(candidate).name
        if path.exists():
            return path
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', required=True)
    ap.add_argument('--out', default='dist')
    ap.add_argument('--base-manifest', default='',
                    help='URL or path of published manifest to union with (single-area dispatches)')
    ap.add_argument('--exclude', default='',
                    help='file listing pack ids to hold at their previous vintage')
    ap.add_argument('--base-assets', default='',
                    help='directory of downloaded base pack assets to carry into a new tag')
    a = ap.parse_args()
    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    excluded = set()
    if a.exclude and Path(a.exclude).exists():
        for line in Path(a.exclude).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith('#'):
                excluded.add(line)
    man = json.load(open(PACKS / 'manifest.json'))
    assets = []
    for p in man['packs']:
        if p['id'] in excluded:
            print('held at previous vintage:', p['id'])
            continue
        src = PACKS / p['id'] / 'pois.json'
        if not src.exists():
            print('missing pack file:', p['id'])
            continue
        slug = p['id'].replace('/', '-') + '.json'
        shutil.copy(src, out / slug)
        assets.append({**p, 'file': slug})
    if a.base_manifest:
        base = {p['id']: p for p in load_base(a.base_manifest).get('packs', [])}
        rebuilt = {x['id'] for x in assets}
        for x in assets:
            base[x['id']] = x  # rebuilt entries win
        if a.base_assets:
            for pid, x in list(base.items()):
                if pid in rebuilt:
                    continue
                src = find_base_asset(a.base_assets, x)
                if not src:
                    print('carried asset missing:', pid, x.get('file'))
                    continue
                target = x.get('file') or (pid.replace('/', '-') + '.json')
                target = Path(target).name
                shutil.copy(src, out / target)
                base[pid] = {**x, 'file': target}
        assets = sorted(base.values(), key=lambda p: p['id'])
        print(f'union: {len(assets)} packs ({len(rebuilt)} rebuilt)')
    json.dump({'tag': a.tag, 'generated_at': man['generated_at'], 'packs': assets},
              open(out / 'manifest.json', 'w'), indent=1)
    print(f'{len(assets)} assets -> {out}')


if __name__ == '__main__':
    main()
