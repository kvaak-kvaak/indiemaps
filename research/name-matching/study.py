"""How well do Southend place names match across sources? Offline, read-only.

Usage: .venv/bin/python research/name-matching/study.py OUT_DIR

Reads frozen inputs already on disk (no network):
  Fresh national audit slice (OSM, Overture, ATP; 4 Nov 2026), FSA register
  files (Southend, Rochford, Castle Point, Basildon; 3 Nov 2026), the
  review-site parquet extract, the Southend address pilot's postcode points.
For every source pair it records the most lenient name rule needed to find a
counterpart nearby, and writes samples for reading.
"""
import collections
import glob
import gzip
import json
import math
import os
import random
import re
import sqlite3
import sys
import tempfile
import unicodedata

import pyarrow.compute as pc
import pyarrow.parquet as pq
from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler

H = os.path.expanduser('~')
FRESH = H + '/Documents/indiemaps-fresh-southend/indiemaps-v2.1-startup-fix'
SLICE = FRESH + '/review/build-monitor/southend-audit-41844496455/southend-national-audit'
REG = FRESH + '/review/build-monitor/registers-41666910454/uk-registers-41666910454'
PILOT = FRESH + '/review/national-pilot/matching-41902953179/southend-matching-review/pack.json'
ADDR = FRESH + '/addresstiles-local/pilots/southend-2026-11-22'
OG = H + '/Documents/indiemaps'
BOX = (0.615, 51.505, 0.825, 51.575)
OUT = None
random.seed(7)

POI_KEYS = ('amenity', 'shop', 'tourism', 'leisure', 'craft', 'office', 'healthcare', 'club')
NOT_VENUE = {'post_box', 'bench', 'parking', 'parking_space', 'toilets', 'telephone', 'waste_basket',
             'bicycle_parking', 'recycling', 'vending_machine', 'charging_station', 'atm', 'shelter',
             'drinking_water', 'grit_bin', 'waste_disposal', 'post_depot', 'parcel_locker',
             'motorcycle_parking', 'bbq', 'clock', 'loading_dock', 'letter_box', 'water_point'}
FSA_OUT_OF_SCOPE = {'Mobile caterer', 'School/college/university', 'Hospitals/Childcare/Caring Premises',
                    'Manufacturers/packers', 'Distributors/Transporters', 'Farmers/growers',
                    'Importers/Exporters'}
VETO_AMENITY = {'school', 'kindergarten', 'college', 'university', 'childcare'}
VETO_LEISURE = {'park', 'pitch', 'playground', 'nature_reserve', 'garden', 'common'}
PC_RE = re.compile(r'\b([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})\b', re.I)


def in_box(lat, lon):
    return lat is not None and lon is not None and BOX[1] <= lat <= BOX[3] and BOX[0] <= lon <= BOX[2]


def hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def pcnorm(s):
    m = PC_RE.search(s or '')
    return (m.group(1) + m.group(2)).upper() if m else None


# ---------------------------------------------------------------- names
GENERIC = {'the', 'and', 'ltd', 'limited', 'plc', 'llp', 'co', 'uk', 'restaurant', 'restaurants', 'cafe',
           'bar', 'takeaway', 'take', 'away', 'pub', 'bistro', 'cafe bar', 'company', 'group', 'of', 'at',
           'store', 'stores', 'shop', 'branch', 'mr', 'mrs', 'ms', 'miss'}
LOCALITY = {'southend', 'southendonsea', 'leigh', 'leighonsea', 'westcliff', 'westcliffonsea', 'on', 'sea',
            'essex', 'shoeburyness', 'shoebury', 'thorpe', 'bay', 'southchurch', 'prittlewell', 'eastwood',
            'hadleigh', 'benfleet', 'rochford', 'rayleigh', 'canvey', 'island', 'hockley', 'chalkwell'}


def fold(s):
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = s.replace('&', ' and ').replace("'s ", 's ').replace('’s ', 's ')
    s = re.sub(r"['’`]", '', s)
    s = re.sub(r'[^\w\s]', ' ', s)
    return ' '.join(s.split())


def core(name):
    """Trading name: after 't/a', before a ' - branch' suffix, without brackets."""
    n = name or ''
    m = re.search(r'\b(?:t/a|ta|trading as)\b[:\s]+(.+)$', n, re.I)
    if m and '/' in n[:m.start() + 4] or (m and 'trading as' in n.lower()):
        n = m.group(1)
    n = re.sub(r'\([^)]*\)', ' ', n)
    n = re.split(r'\s[-–|]\s', n)[0]
    return n


def toks(name):
    t = fold(core(name)).split()
    return [x for x in t if x not in GENERIC and x not in LOCALITY]


def level(a, b):
    """Most strict rule under which names a and b agree; None if they don't."""
    if not a or not b:
        return None
    if a.strip().lower() == b.strip().lower():
        return 'L0 exact'
    fa, fb = fold(a), fold(b)
    if fa == fb or fa.replace(' ', '') == fb.replace(' ', ''):
        return 'L1 punctuation/spacing'
    ta, tb = toks(a), toks(b)
    ca, cb = ''.join(ta), ''.join(tb)
    if ta and tb:
        sa, sb = set(ta), set(tb)
        short, long_ = (sa, sb) if len(sa) <= len(sb) else (sb, sa)
        if ca == cb or (short <= long_ and max(len(x) for x in short) >= 3):
            return 'L2 descriptors/containment'
        if len(ca) >= 4 and len(cb) >= 4 and (ca in cb or cb in ca):
            return 'L2 descriptors/containment'
    if ca and cb and len(ca) >= 4 and len(cb) >= 4:
        if fuzz.ratio(ca, cb) >= 90 or JaroWinkler.similarity(ca, cb) >= 0.95 \
                or fuzz.token_sort_ratio(' '.join(ta), ' '.join(tb)) >= 90:
            return 'L3 fuzzy'
    return None


LEVELS = ['L0 exact', 'L1 punctuation/spacing', 'L2 descriptors/containment', 'L3 fuzzy']

# ---------------------------------------------------------------- addresses
ABBR = {'rd': 'road', 'ave': 'avenue', 'av': 'avenue', 'cres': 'crescent', 'dr': 'drive', 'ln': 'lane',
        'gdns': 'gardens', 'pde': 'parade', 'cl': 'close', 'ct': 'court', 'sq': 'square', 'tce': 'terrace',
        'st': 'street', 'hwy': 'highway'}
NUM_STREET = re.compile(r'^(?:unit|units|shop|kiosk|flat)?\s*(\d+)[a-z]?(?:\s*[-/&]\s*\d+[a-z]?)?\s*,?\s+([a-z][a-z\s]+)$')


def addr_key(text):
    for seg in (text or '').split(','):
        s = fold(seg)
        m = NUM_STREET.match(s)
        if m:
            street = ' '.join(ABBR.get(w, w) for w in m.group(2).split())
            return (m.group(1), street)
    return None


# ---------------------------------------------------------------- loaders
def postcode_points():
    pts = {}
    tmp = tempfile.mkdtemp()
    for f in glob.glob(ADDR + '/postcode-*.db.gz'):
        p = os.path.join(tmp, os.path.basename(f)[:-3])
        with gzip.open(f) as src, open(p, 'wb') as dst:
            dst.write(src.read())
        c = sqlite3.connect(p)
        for pc_, lon, lat in c.execute('select postcode, lon, lat from records'):
            if pc_:
                pts[pc_.replace(' ', '').upper()] = (lat, lon)
    return pts


def load_osm():
    out = []
    for e in json.load(open(SLICE + '/osm.json'))['elements']:
        t = e.get('tags') or {}
        if not t.get('name'):
            continue
        kinds = [(k, t[k]) for k in POI_KEYS if k in t]
        if not kinds or all(v in NOT_VENUE for _, v in kinds):
            continue
        lat = e.get('lat') or (e.get('center') or {}).get('lat')
        lon = e.get('lon') or (e.get('center') or {}).get('lon')
        if lat is None and 'bounds' in e:
            b = e['bounds']
            lat, lon = (b['minlat'] + b['maxlat']) / 2, (b['minlon'] + b['maxlon']) / 2
        if not in_box(lat, lon):
            continue
        out.append(dict(src='osm', id=f"{e['type']}/{e['id']}", name=t['name'], lat=lat, lon=lon,
                        pc=pcnorm(t.get('addr:postcode')), cat='%s=%s' % kinds[0],
                        addr=((t.get('addr:housenumber', '').split(';')[0].split('-')[0].strip(),
                               ' '.join(ABBR.get(w, w) for w in fold(t.get('addr:street', '')).split()))
                              if t.get('addr:housenumber') and t.get('addr:street') else None),
                        fhrs=t.get('fhrs:id'), brand=t.get('brand'),
                        veto=t.get('amenity') in VETO_AMENITY or t.get('leisure') in VETO_LEISURE))
    return out


def load_overture():
    out = []
    for r in json.load(open(SLICE + '/overture.json')):
        name = (r.get('names') or {}).get('primary')
        b = r.get('bbox') or {}
        if not name or not b:
            continue
        lat, lon = (b['ymin'] + b['ymax']) / 2, (b['xmin'] + b['xmax']) / 2
        if not in_box(lat, lon):
            continue
        a = (r.get('addresses') or [{}])[0] or {}
        out.append(dict(src='overture', id=r['id'], name=name, lat=lat, lon=lon, pc=pcnorm(a.get('postcode')),
                        cat=r.get('basic_category'), addr=addr_key(a.get('freeform')),
                        conf=r.get('confidence'), brand=((r.get('brand') or {}).get('names') or {}).get('primary'),
                        veto=bool(re.search(r'school|^park$|playground|nursery', r.get('basic_category') or '')),
                        datasets=sorted({s.get('dataset') for s in r.get('sources') or []})))
    return out


def load_atp():
    out = []
    for f in json.load(open(SLICE + '/atp.json')):
        p = f.get('properties') or {}
        lon, lat = (f.get('geometry') or {}).get('coordinates') or (None, None)
        if not p.get('name') or not in_box(lat, lon):
            continue
        out.append(dict(src='atp', id=f"{f.get('spider')}/{p.get('ref') or f.get('id')}", name=p['name'],
                        lat=lat, lon=lon, pc=pcnorm(p.get('addr:postcode')), cat=p.get('shop') or p.get('amenity'),
                        brand=p.get('brand'),
                        addr=addr_key(p.get('addr:street_address') or ' '.join(
                            x for x in (p.get('addr:housenumber'), p.get('addr:street')) if x))))
    return out


def load_fsa(pcs):
    out, no_pos = [], 0
    for la in ('46', '15', '9', '6'):
        est = json.load(open(f'{REG}/{la}.json'))['FHRSEstablishment']['EstablishmentCollection']
        if isinstance(est, dict):
            est = est['EstablishmentDetail']
        est = [e.get('EstablishmentDetail', e) if isinstance(e, dict) else e for e in est]
        for r in est:
            g = r.get('Geocode') or {}
            lat, lon, how = None, None, None
            if g.get('Latitude'):
                lat, lon, how = float(g['Latitude']), float(g['Longitude']), 'fsa_geocode'
            elif pcnorm(r.get('PostCode')) in pcs:
                (lat, lon), how = pcs[pcnorm(r.get('PostCode'))], 'postcode_point'
            if lat is None:
                no_pos += 1
                continue
            if not in_box(lat, lon):
                continue
            lines = ', '.join(r.get(f'AddressLine{i}') or '' for i in (1, 2, 3, 4))
            out.append(dict(src='fsa', id=str(r['FHRSID']), name=r.get('BusinessName'), lat=lat, lon=lon,
                            pc=pcnorm(r.get('PostCode')), cat=r.get('BusinessType'), addr=addr_key(lines),
                            how=how, in_scope=r.get('BusinessType') not in FSA_OUT_OF_SCOPE))
    return out, no_pos


def load_parquet():
    t = pq.read_table(OG + '/data/ta-extract.parquet',
                      columns=['restaurant_name', 'address', 'latitude', 'longitude', 'cuisines'])
    m = pc.and_(pc.and_(pc.greater_equal(t['latitude'], BOX[1]), pc.less_equal(t['latitude'], BOX[3])),
                pc.and_(pc.greater_equal(t['longitude'], BOX[0]), pc.less_equal(t['longitude'], BOX[2])))
    out = []
    for i, r in enumerate(t.filter(m).to_pylist()):
        out.append(dict(src='parquet', id=f'pq{i}', name=r['restaurant_name'], lat=r['latitude'],
                        lon=r['longitude'], pc=pcnorm(r['address']), cat=r['cuisines'],
                        addr=addr_key(r['address']), full_address=r['address']))
    return out


# ---------------------------------------------------------------- matching
class Grid:
    def __init__(self, rows, cell=0.004):
        self.cell, self.g = cell, collections.defaultdict(list)
        for r in rows:
            self.g[(int(r['lat'] / cell), int(r['lon'] / cell))].append(r)

    def near(self, lat, lon, radius_m):
        k = math.ceil(radius_m / 280) + 1
        ci, cj = int(lat / self.cell), int(lon / self.cell)
        for i in range(ci - k, ci + k + 1):
            for j in range(cj - k, cj + k + 1):
                for r in self.g.get((i, j), ()):
                    d = hav((lat, lon), (r['lat'], r['lon']))
                    if d <= radius_m:
                        yield r, d


def best(x, grid, radius):
    """Best name level reached by any candidate within radius, plus address-only hits."""
    found = {}
    addr_hits = []
    for y, d in grid.near(x['lat'], x['lon'], radius):
        lv = level(x['name'], y['name'])
        pc_ok = not (x.get('pc') and y.get('pc')) or x['pc'] == y['pc']
        if lv:
            cur = found.get(lv)
            if cur is None or d < cur[1]:
                found[lv] = (y, d, pc_ok)
        elif x.get('addr') and y.get('addr') and x['addr'] == y['addr'] and pc_ok:
            addr_hits.append((y, d))
    for lv in LEVELS:
        if lv in found:
            y, d, pc_ok = found[lv]
            return lv, y, d, pc_ok
    if addr_hits:
        y, d = min(addr_hits, key=lambda t: t[1])
        return 'L4 same address, different name', y, d, True
    return None, None, None, None


def run_pair(xs, ys, radius, label, samples):
    grid = Grid(ys)
    counts = collections.Counter()
    pc_conflicts = collections.Counter()
    for x in xs:
        lv, y, d, pc_ok = best(x, grid, radius)
        counts[lv or 'none'] += 1
        if lv and not pc_ok:
            pc_conflicts[lv] += 1
        if lv:
            x.setdefault('hits', {})[label] = (lv, y, d)
            samples[(label, lv)].append((x, y, d, pc_ok))
    return counts, pc_conflicts


def main():
    global OUT
    OUT = sys.argv[1]
    os.makedirs(OUT, exist_ok=True)
    pcs = postcode_points()
    src = {'osm': load_osm(), 'overture': load_overture(), 'atp': load_atp(), 'parquet': load_parquet()}
    fsa, fsa_no_pos = load_fsa(pcs)
    src['fsa'] = fsa
    meta = {k: len(v) for k, v in src.items()}
    meta['fsa_without_position'] = fsa_no_pos
    meta['fsa_in_scope'] = sum(1 for r in fsa if r['in_scope'])
    meta['fsa_by_position'] = collections.Counter(r['how'] for r in fsa)
    meta['postcode_points'] = len(pcs)

    pairs = [
        ('parquet', 'osm', 250), ('parquet', 'overture', 250), ('parquet', 'fsa', 300), ('parquet', 'atp', 250),
        ('fsa', 'osm', 300), ('fsa', 'overture', 300), ('fsa', 'atp', 300),
        ('osm', 'overture', 150), ('atp', 'osm', 150), ('atp', 'overture', 150),
    ]
    samples = collections.defaultdict(list)
    results = {}
    for a, b, r in pairs:
        xs = [x for x in src[a] if a != 'fsa' or x['in_scope']]
        label = f'{a}->{b}'
        counts, conflicts = run_pair(xs, src[b], r, label, samples)
        results[label] = dict(n=len(xs), radius_m=r, counts=dict(counts), postcode_conflicts=dict(conflicts))

    # parquet rows with a counterpart in any source, against OG's recorded matches
    og = json.load(open(OG + '/handoff-southend/ta-matches.json'))
    og_keys = {(fold(m['archive_name']), fold(m['archive_address'])) for m in og}
    pq_any = collections.Counter()
    missed_by_og = []
    for x in src['parquet']:
        hits = x.get('hits', {})
        named = [h[0] for h in hits.values() if h[0] in LEVELS]
        lv = min(named, key=LEVELS.index) if named else ('L4 same address, different name' if hits else None)
        pq_any[lv or 'none'] += 1
        in_og = (fold(x['name']), fold(x['full_address'])) in og_keys
        if lv in LEVELS and not in_og:
            missed_by_og.append((x, lv, {k: (h[0], h[1]['name'], round(h[2])) for k, h in hits.items()}))
    results['parquet->any'] = dict(n=len(src['parquet']), counts=dict(pq_any), og_matched=len(og),
                                   name_match_not_in_og=len(missed_by_og))

    # FSA links each builder actually made, for comparison
    og_pois = json.load(open(OG + '/data/pois.json'))
    og_links = sum(1 for p in og_pois if p.get('fsa_id') and (p.get('osm_id') or p.get('overture_id')
                                                             or 'atp' in (p.get('sources') or [])))
    fresh = json.load(open(PILOT))['places']
    fresh_links = sum(1 for p in fresh if any(r.get('source') == 'fsa' for r in p.get('registries') or []))
    fsa_spatial = collections.Counter()
    for x in src['fsa']:
        if not x['in_scope']:
            continue
        hits = {k: h for k, h in x.get('hits', {}).items() if k in ('fsa->osm', 'fsa->overture', 'fsa->atp')}
        named = [h[0] for h in hits.values() if h[0] in LEVELS]
        lv = min(named, key=LEVELS.index) if named else ('L4 same address, different name' if hits else 'none')
        fsa_spatial[lv] += 1
    results['fsa->any spatial'] = dict(n=meta['fsa_in_scope'], counts=dict(fsa_spatial),
                                       og_fsa_records_linked_to_spatial=og_links,
                                       fresh_pilot_fsa_links=fresh_links)

    json.dump(dict(meta=meta, results=results), open(OUT + '/results.json', 'w'), indent=1, default=str)

    # samples for reading
    with open(OUT + '/samples.txt', 'w') as f:
        for (label, lv), rows in sorted(samples.items()):
            if lv == 'L0 exact':
                continue
            f.write(f'\n## {label} {lv}: {len(rows)} (sample of 25)\n')
            for x, y, d, pc_ok in random.sample(rows, min(25, len(rows))):
                f.write(f"  {x['name']!r:45.45} | {y['name']!r:45.45} | {d:5.0f} m"
                        f"{'' if pc_ok else ' | POSTCODE DIFFERS'}\n")
        f.write(f'\n## parquet rows name-matched here but absent from OG ta-matches: {len(missed_by_og)} '
                f'(sample of 40)\n')
        for x, lv, hits in random.sample(missed_by_og, min(40, len(missed_by_og))):
            f.write(f"  {x['name']!r:40.40} [{lv}] {json.dumps(hits)[:200]}\n")
    print(json.dumps(dict(meta=meta, results=results), indent=1, default=str))


if __name__ == '__main__':
    main()
