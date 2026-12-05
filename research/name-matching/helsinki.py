"""Review-site rows in Helsinki matched to OG's Helsinki pack, v3 rules plus Finnish words.

Usage: .venv/bin/python research/name-matching/helsinki.py OUT_DIR
Offline: reads ~/Documents/indiemaps/dist/eu-fi-uusimaa-helsinki.json and
data/ta-extract.parquet. Compares with the pack's own 'ta' links (OG).
"""
import collections
import json
import os
import random
import sys

import pyarrow.compute as pc
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match_v2 as M  # noqa: E402
import study as S  # noqa: E402

random.seed(3)
S.GENERIC |= {'ravintola', 'ravintolat', 'kahvila', 'kahvio', 'baari', 'oy', 'ab', 'ky', 'tmi', 'oyj',
              'restaurang', 'kafe', 'krog', 'bistro', 'pizzeria', 'grilli', 'lounas', 'lounasravintola',
              'cafeteria', 'kebab', 'pizza', 'sushi', 'bar', 'pub', 'cafe', 'coffee'}
S.LOCALITY.clear()
S.LOCALITY |= {'helsinki', 'helsingfors', 'hki', 'kamppi', 'kallio', 'toolo', 'punavuori', 'kruununhaka',
               'ullanlinna', 'eira', 'katajanokka', 'hakaniemi', 'sornainen', 'vallila', 'pasila', 'munkkiniemi',
               'lauttasaari', 'herttoniemi', 'itakeskus', 'malmi', 'kannelmaki', 'ruoholahti', 'jatkasaari',
               'kalasatama', 'arabianranta', 'meilahti', 'espoo', 'vantaa', 'tapiola', 'leppavaara', 'otaniemi',
               'tikkurila', 'kluuvi', 'keskusta', 'city', 'kaisaniemi', 'stockmann', 'forum', 'kamppi'}


class FiNamer(M.Namer):
    def cover(self, a, b):
        tot = got = info = 0.0
        for t in a:
            w = self.idf(t)
            tot += w
            best = 0.0
            for u in b:
                if t == u:
                    best = 1.0
                    break
                lo, hi = sorted((t, u), key=len)
                if len(lo) >= 4 and hi.startswith(lo) and len(hi) - len(lo) <= 2:   # genitive: fazerin/fazer
                    best = max(best, 0.9)
                elif len(t) >= 5 and len(u) >= 5 and M.Levenshtein.distance(t, u) <= 1:
                    best = max(best, 0.9)
            got += w * best
            info += w * best
        return (got / tot if tot else 0.0), info


def main():
    out = sys.argv[1]
    H = os.path.expanduser('~')
    pois = json.load(open(H + '/Documents/indiemaps/dist/eu-fi-uusimaa-helsinki.json'))
    ys = [dict(src='pack', id=p['id'], name=p['name'], lat=p['lat'], lon=p['lng'], pc=None, addr=None,
               brand=None, veto=False, ta='ta' in (p.get('sources') or []))
          for p in pois if p.get('name') and p.get('lat') is not None]
    lats = [y['lat'] for y in ys]
    lons = [y['lon'] for y in ys]
    box = (min(lons), min(lats), max(lons), max(lats))
    t = pq.read_table(H + '/Documents/indiemaps/data/ta-extract.parquet',
                      columns=['restaurant_name', 'address', 'latitude', 'longitude', 'country'])
    m = pc.and_(pc.equal(t['country'], 'Finland'), pc.and_(
        pc.and_(pc.greater_equal(t['latitude'], box[1]), pc.less_equal(t['latitude'], box[3])),
        pc.and_(pc.greater_equal(t['longitude'], box[0]), pc.less_equal(t['longitude'], box[2]))))
    xs = [dict(src='parquet', id=f'pq{i}', name=r['restaurant_name'], lat=r['latitude'], lon=r['longitude'],
               pc=None, addr=None) for i, r in enumerate(t.filter(m).to_pylist()) if r['restaurant_name']]
    namer = FiNamer(xs + ys)
    mm, _ = M.match(namer, xs, ys)
    strict = 0
    grid = S.Grid(ys)
    for x in xs:
        if any(S.level(x['name'], y['name']) in ('L0 exact', 'L1 punctuation/spacing') and d <= 100
               for y, d in grid.near(x['lat'], x['lon'], 100)):
            strict += 1
    rows = [(x['name'], mm[x['id']][1]['name'], round(mm[x['id']][2]), mm[x['id']][0]) for x in xs if x['id'] in mm]
    nonexact = [r for r in rows if r[0].strip().lower() != r[1].strip().lower()]
    un = [x['name'] for x in xs if x['id'] not in mm]
    res = dict(box=box, parquet_rows=len(xs), pack_places=len(ys),
               og_pack_places_with_ta=sum(y['ta'] for y in ys),
               strict_exact_100m=strict, v3_matched=len(mm),
               v3_rules=dict(collections.Counter(v[0] for v in mm.values())),
               v3_hits_on_og_ta_places=sum(1 for v in mm.values() if v[1]['ta']),
               v3_names_not_identical=len(nonexact))
    json.dump(res, open(out + '/helsinki-results.json', 'w'), indent=1)
    with open(out + '/helsinki-samples.txt', 'w') as f:
        f.write('## accepted, names not identical (sample of 40)\n')
        for r in random.sample(nonexact, min(40, len(nonexact))):
            f.write(f'  {r[0]!r:42.42} | {r[1]!r:42.42} | {r[2]:4d} m | {r[3]}\n')
        f.write(f'\n## parquet rows with no counterpart ({len(un)}, sample of 40)\n')
        for n in random.sample(un, min(40, len(un))):
            f.write(f'  {n!r}\n')
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
