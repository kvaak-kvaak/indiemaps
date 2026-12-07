"""The build workflow's shared steps around the per-area jobs.

  python -m builder.prepare plan [--list crawl]       # areas=[...] for the job matrix
  python -m builder.prepare fetch --cache cache       # national downloads, once per run (Actions only)
  python -m builder.prepare publish --built built --previous prev/manifest.json --out release --tag build-N

publish merges the areas that passed into one release and one manifest. An area that was held back
(a source failed, a named case failed) keeps its entry from the previous manifest, which still points
at the release it was built in.
"""
import argparse
import json
import os
import shutil
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGIONS = ROOT / 'regions'
REPORT_FILES = ('report.md', 'report.json', 'positions-review.csv', 'positions-review.geojson')


def plan(which='build'):
    """Areas from regions/build.yaml or regions/crawl.yaml, unless named in $ASKED."""
    import yaml
    asked = (os.environ.get('ASKED') or '').split()
    areas = asked or yaml.safe_load((REGIONS / f'{which}.yaml').read_text())['areas']
    missing = [a for a in areas if not (REGIONS / f'{a}.json').exists()]
    if missing:
        raise SystemExit(f'No region file for {missing}')
    print('areas=' + json.dumps(areas))


def fetch(cache):
    from builder.common import actions_only
    from builder.sources import atp, ch, osm
    actions_only()
    areas = json.loads(os.environ['AREAS'])
    regions = [json.loads((REGIONS / f'{a}.json').read_text()) for a in areas]
    extracts = sorted({x for r in regions for x in r.get('geofabrik', ())})
    countries = sorted({r['country'] for r in regions})
    # Each step may fail on its own; the area jobs then fetch or fall back for themselves.
    for what, step in [*((f'AllThePlaces {c}', lambda c=c: atp.national(cache, c)) for c in countries),
                       ('Companies House', lambda: ch.national(cache) if 'GB' in countries else None),
                       ('Geofabrik', lambda: osm.geofabrik(dict(geofabrik=extracts), cache, failed, False))]:
        failed = {}
        try:
            print(what, step(), failed or '', flush=True)
        except Exception:
            traceback.print_exc()
            print(f'{what}: failed here; the area jobs will try again', flush=True)


def publish(built, previous, out, tag):
    built, out = Path(built), Path(out)
    files = out / 'files'
    files.mkdir(parents=True, exist_ok=True)
    entries, rows, attribution = {}, [], None
    for d in sorted(p for p in built.iterdir() if p.is_dir()):
        area = d.name.removesuffix('-build')
        report = json.loads((d / 'report.json').read_text()) if (d / 'report.json').exists() else {}
        man = d / 'app' / 'manifest.json'
        ok = (d / 'PASSED').exists() and man.exists()
        rows.append((area, ok, report))
        if not ok:
            continue
        m = json.loads(man.read_text())
        attribution = m.get('attribution', attribution)
        for e in m['regions']:
            entries[e['id']] = e
        for f in (d / 'app').iterdir():
            if f.name.endswith(('.pmtiles', '.db.gz')):
                shutil.copy(f, files / f.name)
        for name in REPORT_FILES:
            if (d / name).exists():
                shutil.copy(d / name, files / f'{area}-{name}')
    kept = []
    prev = Path(previous) if previous else None
    if prev and prev.exists():
        old = json.loads(prev.read_text())
        attribution = attribution or old.get('attribution')
        for e in old.get('regions', []):
            if e['id'] not in entries:
                entries[e['id']] = e
                kept.append(e['id'])
    manifest = dict(status='new-builder-test', regions=sorted(entries.values(), key=lambda e: e['id']),
                    attribution=attribution)
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
    lines = [f'# {tag}', '', '| Area | Published | Places | Pinned | Search only | Answer key found / wrong |',
             '|---|---|---|---|---|---|']
    for area, ok, r in rows:
        st = (r.get('places') or {}).get('by_status', {})
        key = r.get('answer_key') or {}
        lines.append(f"| {area} | {'yes' if ok else 'held back'} | {(r.get('places') or {}).get('in_region', '')} | "
                     f"{st.get('open', '')} | {st.get('unknown', '')} | {key.get('found', '')} / {key.get('wrong', '')} |")
    if kept:
        lines += ['', f'Kept from the previous manifest: {", ".join(sorted(kept))}.']
    lines += ['', 'Each area has its own report in the files below.']
    (out / 'notes.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('step', choices=['plan', 'fetch', 'publish'])
    ap.add_argument('--cache', default='cache')
    ap.add_argument('--list', default='build', choices=['build', 'crawl'])
    ap.add_argument('--built')
    ap.add_argument('--previous')
    ap.add_argument('--out')
    ap.add_argument('--tag')
    a = ap.parse_args()
    if a.step == 'plan':
        plan(a.list)
    elif a.step == 'fetch':
        fetch(a.cache)
    else:
        publish(a.built, a.previous, a.out, a.tag)


if __name__ == '__main__':
    sys.exit(main())
