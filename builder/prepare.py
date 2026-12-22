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
    """Areas from regions/build.yaml or regions/crawl.yaml, unless named in $ASKED; and their countries."""
    import yaml
    asked = (os.environ.get('ASKED') or '').split()
    areas = asked or yaml.safe_load((REGIONS / f'{which}.yaml').read_text())['areas']
    missing = [a for a in areas if not (REGIONS / f'{a}.json').exists()]
    if missing:
        raise SystemExit(f'No region file for {missing}')
    print('areas=' + json.dumps(areas))
    print('countries=' + '-'.join(sorted({json.loads((REGIONS / f'{a}.json').read_text())['country'] for a in areas})))


def regions_for(areas):
    return [json.loads((REGIONS / f'{a}.json').read_text()) for a in areas]


def fetch(cache):
    from builder.common import actions_only
    from builder.sources import atp, ch, osnames
    actions_only()
    regions = regions_for(json.loads(os.environ['AREAS']))
    countries = sorted({r['country'] for r in regions})
    # Each step may fail on its own; the area jobs then fetch or fall back for themselves.
    for what, step in [('AllThePlaces ' + ', '.join(countries), lambda: atp.nationals(cache, countries)),
                       ('Companies House', lambda: ch.national(cache) if 'GB' in countries else None),
                       ('OS names and postcodes', lambda: osnames.national(cache) if 'GB' in countries else None)]:
        try:
            print(what, step(), flush=True)
        except Exception:
            traceback.print_exc()
            print(f'{what}: failed here; the area jobs will try again', flush=True)
    missing = boxes(regions, cache, budget_min=70)
    output('osm_missing', ' '.join(missing))
    output('osm_key', osm_key(cache))


def boxes(regions, cache, only=None, budget_min=None, workers=3):
    """Cut the box of every area whose extracts Geofabrik has updated since its box was cut, from
    fresh downloads; returns the extracts that could not be downloaded. Only `only` when given.

    Geofabrik serves runners at a few hundred kB/s to 2 MB/s a connection (Belgium took 55 minutes on
    14 Dec and the job ran out of time), so three extracts download at once. None starts after
    budget_min minutes: those are left to the second runner (the extracts job) or the last good box."""
    import concurrent.futures
    import threading
    import time
    from builder.sources import osm
    start = time.monotonic()
    names = sorted({x for r in regions for x in r['geofabrik']} & set(only or [x for r in regions for x in r['geofabrik']]))
    published = {ex: osm.published(ex) for ex in names}
    stale = [r for r in regions if set(r['geofabrik']) & set(names) and not osm.box_current(r, cache, published)]
    wanted = sorted({x for r in stale for x in r['geofabrik']})
    print(f'OSM: {len(regions) - len(stale)} area boxes current; {len(stale)} to cut from {wanted or "nothing"}', flush=True)
    failed, lock = {}, threading.Lock()

    def one(ex):
        if budget_min is not None and time.monotonic() - start > budget_min * 60:
            with lock:
                failed[ex] = f'not started within {budget_min} minutes'
            return
        t0, got, fail = time.monotonic(), {}, {}
        try:
            got = osm.geofabrik(dict(geofabrik=[ex]), cache, fail, False)
        except Exception as err:
            traceback.print_exc()
            fail[ex] = str(err)
        if ex not in got:
            with lock:
                failed.update(fail or {ex: 'no file'})
            return
        records = {ex: osm.record(ex, *got[ex])}
        done = [r for r in stale if r['geofabrik'] == [ex]]
        for r in done:
            osm.cut_box(r, got, records, cache)
        print(f'{ex}: cut {[r["id"] for r in done]} in {(time.monotonic() - t0) / 60:.0f} min', flush=True)
        # One file at a time per worker, deleted once its areas are cut: a country's file can pass 1 GB.
        got[ex][0].unlink()

    # The largest first, so the slow ones don't start last.
    order = sorted(wanted, key=lambda ex: -SIZE_HINT.get(ex, 0))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, order))
    # An area over more than one extract (none yet) would need them together; it then falls back.
    multi = [r['id'] for r in stale if len(r['geofabrik']) > 1]
    if multi:
        print(f'OSM: areas over several extracts are not cut here: {multi}', flush=True)
    print('Geofabrik failures:', failed or 'none', flush=True)
    return sorted(failed)


# Rough sizes in MB (Geofabrik, Dec 2026), only to order the downloads.
SIZE_HINT = {'europe/norway': 1300, 'europe/sweden': 700, 'europe/finland': 650, 'europe/belgium': 650,
             'europe/united-kingdom/england/greater-london': 120, 'europe/france/ile-de-france': 330,
             'europe/ireland-and-northern-ireland': 300, 'europe/united-kingdom/england/essex': 60}


def osm_key(cache):
    from builder.sources import osm
    return osm.boxes_key(cache)


def extracts(cache):
    """Geofabrik refuses some runners' addresses for minutes at a time (7 Dec: two runners refused, a
    third served). A second runner tries the extracts the first could not get, a few rounds, and
    cuts those areas' boxes, so the area jobs share one download instead of each trying on its own."""
    import time
    from builder.common import actions_only
    actions_only()
    regions = regions_for(json.loads(os.environ['AREAS']))
    wanted = (os.environ.get('MISSING') or '').split()
    for attempt in range(3):
        wanted = boxes(regions, cache, only=wanted, budget_min=50)
        print(f'Round {attempt + 1}: still missing {wanted or "nothing"}', flush=True)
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
    entries, rows, credits, older = {}, [], [], []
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
        credits += [c for c in (m.get('attribution') or '').split('; ') if c and c not in credits]
        for e in m['regions']:
            entries[e['id']] = e
        for f in (d / 'app').iterdir():
            if f.name.endswith(('.pmtiles', '.db.gz')):
                shutil.copy(f, files / f.name)
    reports.close()
    kept = []
    # Every published area's credits, and those of areas kept from the last manifest.
    credits += [c for c in (old.get('attribution') or '').split('; ') if c and c not in credits]
    attribution = '; '.join(credits) or None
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
