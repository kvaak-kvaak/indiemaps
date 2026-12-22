"""Build one region: fetch (Actions only) and build.

  python -m builder.run --region southend --fetch --out out     # on Actions
  python -m builder.run --region southend --out out             # rebuild from out/inputs
"""
import argparse
import csv
import datetime
import gzip
import json
from pathlib import Path

import os

import yaml

from builder import assemble, lastgood, package, report, specimens
from builder.common import read_rows, write_json
from builder.sources import alimconfiance, atp, ch, chain, cro, fsa, osm, osnames, overture, reviews, servicemap, site

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {'osm': osm, 'atp': atp, 'chain': chain, 'overture': overture, 'fsa': fsa, 'ch': ch, 'cro': cro, 'servicemap': servicemap,
           'alimconfiance': alimconfiance, 'site': site}
REQUIRED = {'osm'}
# Credits for the sources an area used; publish joins every area's (prepare.py).
CREDITS = (('osm', 'OpenStreetMap contributors (ODbL)'), ('overture', 'Overture Maps Foundation (CDLA-Permissive-2.0)'),
           ('atp', 'AllThePlaces (CC0)'), ('fsa', 'Food Standards Agency (OGL)'), ('ch', 'Companies House (OGL)'),
           ('servicemap', servicemap.ATTRIBUTION), ('alimconfiance', alimconfiance.ATTRIBUTION),
           ('cro', cro.ATTRIBUTION))


def fetch(region, cache, inputs, last, today):
    """Three tries a source; then its last good copy for the area (D19); then an error snapshot."""
    snaps = {}
    for name, mod in SOURCES.items():
        snaps[name] = lastgood.fetch(name, lambda mod=mod: mod.fetch(region, cache, inputs), inputs, last, today)
        print(f'{name}: {snaps[name].get("rows")} rows', flush=True)
        if name in REQUIRED and 'error' in snaps[name]:
            write_json(snaps, inputs / 'snapshots.json')
            raise SystemExit(f'{name} failed and has no usable last good copy: {snaps[name]["error"]}')
    # Streets, places and postcodes: for the search database only, not a source of places.
    snaps['names'] = lastgood.fetch('names', lambda: osnames.fetch(region, cache, inputs), inputs, last, today)
    print(f'names: {snaps["names"].get("rows")} rows', flush=True)
    write_json(snaps, inputs / 'snapshots.json')
    return snaps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--region', required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--cache', type=Path, default=Path('cache'))
    ap.add_argument('--fetch', action='store_true')
    ap.add_argument('--last', type=Path, help='last good copies of each source (default cache/last/<region>)')
    ap.add_argument('--as-of', default=datetime.date.today().isoformat())
    ap.add_argument('--package', metavar='BASE_URL', help='also write the app files, served from BASE_URL')
    a = ap.parse_args()
    region = json.loads((ROOT / 'regions' / f'{a.region}.json').read_text())
    inputs = a.out / 'inputs'
    last = a.last or a.cache / 'last' / a.region
    snaps = fetch(region, a.cache, inputs, last, datetime.date.today()) if a.fetch else json.loads((inputs / 'snapshots.json').read_text())
    rows = {n: read_rows(inputs / f'{n}.parquet') for n in SOURCES if (inputs / f'{n}.parquet').exists() and 'error' not in snaps.get(n, {})}
    as_of = datetime.date.fromisoformat(a.as_of)
    # decisions/<region>.yaml by hand, plus generated files such as <region>-fresh.yaml (the user's Fresh reviews)
    dfiles = sorted((ROOT / 'decisions').glob(f'{a.region}.yaml')) + sorted((ROOT / 'decisions').glob(f'{a.region}-*.yaml'))
    decisions = [d for f in dfiles for d in (yaml.safe_load(f.read_text()) or [])]
    hosts_file = inputs / 'atp-hosts.json'
    hosts = json.loads(hosts_file.read_text()) if hosts_file.exists() and 'error' not in snaps.get('atp', {}) else None
    # The review cut is decrypted in memory and never saved with the inputs (D27).
    review_rows, snaps['reviews'] = reviews.load(region, a.cache)
    places, audit, stats, namer = assemble.build(region, rows, as_of, region.get('overture_min_confidence', 0.77), decisions,
                                                 brand_hosts=hosts, reviews=review_rows)
    key = assemble.answer_key(namer, rows, places)
    # None: inputs saved before names were fetched (an offline rebuild of an older build).
    names = None if 'names' not in snaps else [] if 'error' in snaps['names'] else osnames.read(inputs / 'names.parquet')
    cases = specimens.run(region['id'], places, names)
    pos, review = report.positions(places)
    s = report.summary(region, snaps, stats, places, audit, key, cases, pos)
    out = a.out
    with gzip.open(out / 'places.jsonl.gz', 'wt') as f:
        for p in places:
            if p['in_region']:
                f.write(json.dumps(p, ensure_ascii=False, separators=(',', ':')) + '\n')
    with gzip.open(out / 'audit.jsonl.gz', 'wt') as f:
        for x in audit:
            f.write(json.dumps(x, ensure_ascii=False) + '\n')
    write_json(s, out / 'report.json')
    write_json(key, out / 'answer-key.json')
    (out / 'report.md').write_text(report.markdown(s, key))
    write_json(report.review_geojson(review), out / 'positions-review.geojson')
    with (out / 'positions-review.csv').open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['metres', 'name', 'place', 'other_source', 'other_ref', 'osm_precision', 'osm_lat', 'osm_lon', 'other_lat', 'other_lon', 'verdict'])
        for r in review:
            w.writerow([r['metres'], r['name'], r['place'], r['source'], r['other'], r['osm_precision'],
                        r['osm'][1], r['osm'][0], r['other_at'][1], r['other_at'][0], ''])
    if a.package:
        # Android reads rev as a signed 32-bit int.
        rev = int(os.environ.get('GITHUB_RUN_NUMBER', 0)) * 1000 + int(os.environ.get('GITHUB_RUN_ATTEMPT', 1))
        entry, pstats = package.export(region, places, out / 'app', rev, a.package, names or [])
        used = {n for n, snap in snaps.items() if 'error' not in snap and snap.get('rows')}
        credits = [c for n, c in CREDITS if n in used or n == 'osm']
        if names:
            credits.append(osnames.ATTRIBUTION.format(y=as_of.year))
        attribution = '; '.join(credits)
        write_json(dict(status='new-builder-test', regions=[entry], attribution=attribution), out / 'app' / 'manifest.json')
        s['package'] = pstats
        write_json(s, out / 'report.json')
    print(report.markdown(s, key))
    # Gate: nothing is published while a source failed or a named case fails.
    problems = [f'source {n} failed: {snap["error"][:120]}' for n, snap in snaps.items() if 'error' in snap]
    problems += [f'named case {c["id"]} failed: {c["detail"]}' for c in cases if c['status'] == 'fail']
    old = lastgood.stale(snaps)
    if old:
        print('Published with older copies of: ' + '; '.join(old))
    if problems:
        raise SystemExit('Held back, not published:\n- ' + '\n- '.join(problems))


if __name__ == '__main__':
    main()
