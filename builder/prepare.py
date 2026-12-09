"""The build workflow's shared steps around the per-area jobs.

  python -m builder.prepare plan [--list crawl]       # areas=[...] for the job matrix
  python -m builder.prepare fetch --cache cache       # national downloads, once per run or release (Actions only)
  python -m builder.prepare extracts --cache cache    # OSM extracts the fetch job could not get, on another runner
  python -m builder.prepare publish --built built --previous prev/manifest.json --out release --tag build-N

publish merges the areas that passed into one release and one manifest. An area that was held back
(a source failed, a named case failed, or it got clearly worse than its live version) keeps its entry
from the previous manifest, which still points at the release it was built in. problems.md lists
what needs a look; the workflow turns it into a GitHub issue.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import traceback
import zipfile
from pathlib import Path

from builder import lastgood

ROOT = Path(__file__).resolve().parents[1]
REGIONS = ROOT / 'regions'
REPORT_FILES = ('report.md', 'report.json', 'answer-key.json', 'positions-review.csv', 'positions-review.geojson')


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
    from builder.sources import atp, ch, osm, osnames
    actions_only()
    areas = json.loads(os.environ['AREAS'])
    regions = [json.loads((REGIONS / f'{a}.json').read_text()) for a in areas]
    names = sorted({x for r in regions for x in r.get('geofabrik', ())})
    countries = sorted({r['country'] for r in regions})
    # Each step may fail on its own; the area jobs then fetch or fall back for themselves.
    for what, step in [*((f'AllThePlaces {c}', lambda c=c: atp.national(cache, c)) for c in countries),
                       ('Companies House', lambda: ch.national(cache) if 'GB' in countries else None),
                       ('OS names and postcodes', lambda: osnames.national(cache) if 'GB' in countries else None)]:
        try:
            print(what, step(), flush=True)
        except Exception:
            traceback.print_exc()
            print(f'{what}: failed here; the area jobs will try again', flush=True)
    failed, got = {}, {}
    try:
        got = osm.geofabrik(dict(geofabrik=names), cache, failed, False)
    except Exception:
        traceback.print_exc()
    print('Geofabrik', {ex: url for ex, (_, url) in got.items()}, failed or '', flush=True)
    output('osm_missing', ' '.join(sorted(set(names) - set(got))))
    output('osm_key', osm_key(cache))


def osm_key(cache):
    """Cache key of the extracts on hand, from their replication times: saved again only when one changed."""
    from builder.sources import osm
    stamps = sorted((p.name, osm.run(osm.STAMP + [str(p)])) for p in (Path(cache) / 'osm').glob('*.osm.pbf'))
    return 'osm-extracts-' + hashlib.sha1(json.dumps(stamps).encode()).hexdigest()[:16]


def extracts(cache):
    """Geofabrik refuses some runners' addresses for minutes at a time (7 Dec: two runners refused, a
    third served). A second runner tries the extracts the first could not get, a few rounds, so the
    area jobs share one download instead of each trying on its own."""
    import time
    from builder.common import actions_only
    from builder.sources import osm
    actions_only()
    wanted = (os.environ.get('MISSING') or '').split()
    for attempt in range(3):
        failed = {}
        osm.geofabrik(dict(geofabrik=wanted), cache, failed, False)
        wanted = sorted(failed)
        print(f'Round {attempt + 1}: still missing {wanted or "nothing"}', failed or '', flush=True)
        if not wanted:
            break
        if attempt < 2:
            time.sleep(120)
    output('osm_key', osm_key(cache))


def output(name, value):
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
            f.write(f'{name}={value}\n')


# An area is held back when it lost this share or more against its live version (pins, venues in
# search, streets and postcodes), unless the run names it in $ACCEPT after a look.
DROPS = (('pins', lambda e: e.get('pins'), .10), ('search records', lambda e: (e.get('search') or {}).get('records'), .10),
         ('streets and postcodes', lambda e: (e.get('search') or {}).get('names'), .20))


def worse(new, old):
    """Why the new entry is clearly worse than the live one, or ''."""
    if not old:
        return ''
    out = []
    for label, get, share in DROPS:
        a, b = get(new), get(old)
        if a is not None and b and b >= 100 and a < (1 - share) * b:
            out.append(f'{label} fell from {b} to {a}')
    return '; '.join(out)


def publish(built, previous, out, tag):
    built, out = Path(built), Path(out)
    files = out / 'files'
    files.mkdir(parents=True, exist_ok=True)
    prev = Path(previous) if previous else None
    old = json.loads(prev.read_text()) if prev and prev.exists() else {}
    live = {e['id']: e for e in old.get('regions', [])}
    accept = set((os.environ.get('ACCEPT') or '').split())
    entries, rows, attribution, older = {}, [], None, []
    # Every area's reports in one file: four assets an area made ~330 uploads, which GitHub refused
    # as too many at once (build 24).
    reports = zipfile.ZipFile(files / 'reports.zip', 'w', zipfile.ZIP_DEFLATED)
    for d in sorted(p for p in built.iterdir() if p.is_dir()):
        area = d.name.removesuffix('-build')
        report = json.loads((d / 'report.json').read_text()) if (d / 'report.json').exists() else {}
        man = d / 'app' / 'manifest.json'
        ok = (d / 'PASSED').exists() and man.exists()
        # Reports of held-back areas too: they are what needs the look.
        for name in REPORT_FILES:
            if (d / name).exists():
                reports.write(d / name, f'{area}/{name}')
        if not ok:
            failed = [c['id'] for c in report.get('specimen_results', []) if c['status'] == 'fail']
            failed += [n for n, snap in report.get('snapshots', {}).items() if 'error' in snap]
            rows.append((area, False, report, ('failed: ' + ', '.join(failed)) if failed else 'the area job failed'))
            continue
        m = json.loads(man.read_text())
        why = '; '.join(w for e in m['regions'] for w in [worse(e, live.get(e['id']))] if w)
        if why and area not in accept:
            rows.append((area, False, report, why))
            continue
        rows.append((area, True, report, ''))
        older += [f'- **{area}**: {s}' for s in lastgood.stale(report.get('snapshots', {}))]
        attribution = m.get('attribution', attribution)
        for e in m['regions']:
            entries[e['id']] = e
        for f in (d / 'app').iterdir():
            if f.name.endswith(('.pmtiles', '.db.gz')):
                shutil.copy(f, files / f.name)
    reports.close()
    kept = []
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
    for area, ok, r, _ in rows:
        st = (r.get('places') or {}).get('by_status', {})
        key = r.get('answer_key') or {}
        lines.append(f"| {area} | {'yes' if ok else 'held back'} | {(r.get('places') or {}).get('in_region', '')} | "
                     f"{st.get('open', '')} | {st.get('unknown', '')} | {key.get('found', '')} / {key.get('wrong', '')} |")
    if kept:
        lines += ['', f'Kept from the previous manifest: {", ".join(sorted(kept))}.']
    lines += ['', "Each area's report and positions to review are in reports.zip, one folder an area."]
    (out / 'notes.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    held = [f'- **{area}**: {why}' for area, ok, _, why in rows if not ok]
    parts = []
    if held:
        parts += ['Areas held back (their live version stays):', '', *held, '']
    if older:
        parts += ['Published with an older copy of a source after three failed tries (D19); '
                  f'past {lastgood.MAX_AGE_DAYS} days the area is held back instead:', '', *older, '']
    (out / 'problems.md').write_text('\n'.join(parts))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('step', choices=['plan', 'fetch', 'extracts', 'publish'])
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
    elif a.step == 'extracts':
        extracts(a.cache)
    else:
        publish(a.built, a.previous, a.out, a.tag)


if __name__ == '__main__':
    sys.exit(main())
