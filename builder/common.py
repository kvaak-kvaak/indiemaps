"""Shared helpers: names, distances, a spatial grid, HTTP and Parquet I/O."""
import collections
import json
import math
import os
import re
import shutil
import subprocess
import time
import unicodedata
import urllib.request
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

UA = 'IndieMapsBuilder/0.1 (+https://github.com/kvaak-kvaak/indiemaps)'
EARTH_M = 6371000.0


def actions_only():
    """Decision D1: sources are fetched on GitHub Actions, never on a personal computer."""
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('Fetching runs on GitHub Actions only (decision D1). Use --offline with saved inputs.')


def http_get(url, headers=None, timeout=120, tries=5):
    h = {'User-Agent': UA, **(headers or {})}
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
                return r.read()
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(15 * (attempt + 1))


def download(url, path, timeout=600):
    """Stream url to path once; an existing non-empty file is kept. curl over IPv4 when available."""
    path = Path(path)
    if path.exists() and path.stat().st_size:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + '.part')
    if shutil.which('curl'):
        subprocess.run(['curl', '-fL', '--ipv4', '--retry', '6', '--retry-delay', '20', '--retry-all-errors',
                        '--connect-timeout', '60', '--speed-limit', '1000', '--speed-time', '120', '-sS',
                        '-A', UA, '-o', str(part), url], check=True)
        part.replace(path)
        return path
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=timeout) as r, part.open('wb') as f:
                expected = r.headers.get('Content-Length')
                size = 0
                while chunk := r.read(1 << 20):
                    f.write(chunk)
                    size += len(chunk)
            if expected and size != int(expected):
                raise IOError(f'truncated download: {size} of {expected} bytes')
            part.replace(path)
            return path
        except Exception:
            if attempt == 4:
                raise
            time.sleep(30 * (attempt + 1))


# ------------------------------------------------------------------ geometry

def hav(lat1, lon1, lat2, lon2):
    la1, lo1, la2, lo2 = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * EARTH_M * math.asin(min(1.0, math.sqrt(h)))


def grow(bbox, metres):
    """bbox [S, W, N, E] grown by metres on every side."""
    s, w, n, e = bbox
    dlat = metres / 111320.0
    dlon = metres / (111320.0 * math.cos(math.radians((s + n) / 2)))
    return [s - dlat, w - dlon, n + dlat, e + dlon]


def area_test(region, root=None):
    """(lat, lon) -> bool: inside the region's boundary (regions/areas/<id>.geojson), else its box.
    Neighbouring areas' boundaries don't overlap, so each place belongs to exactly one area."""
    if region.get('area'):
        from shapely.geometry import Point, shape
        from shapely.prepared import prep
        root = Path(root) if root else Path(__file__).resolve().parents[1] / 'regions'
        geom = prep(shape(json.loads((root / region['area']).read_text())['geometry']))
        return lambda lat, lon: geom.covers(Point(lon, lat))
    return lambda lat, lon: inside(region['bbox'], lat, lon)


def inside(bbox, lat, lon):
    s, w, n, e = bbox
    return lat is not None and lon is not None and s <= lat <= n and w <= lon <= e


class Grid:
    """Rows with lat/lon, bucketed for radius queries."""

    def __init__(self, rows, cell=0.004):
        self.cell = cell
        self.g = collections.defaultdict(list)
        for r in rows:
            self.g[(int(r['lat'] / cell), int(r['lon'] / cell))].append(r)

    def add(self, r):
        self.g[(int(r['lat'] / self.cell), int(r['lon'] / self.cell))].append(r)

    def near(self, lat, lon, radius_m):
        # Cells to look in: a degree of latitude is 111.2 km (110 km keeps a margin); a degree of
        # longitude that times the cosine at the circle's edge nearest the pole.
        span = radius_m / 110_000
        ki = int(span / self.cell) + 1
        kj = int(span / (self.cell * math.cos(math.radians(min(abs(lat) + span, 89.0))))) + 1
        ci, cj = int(lat / self.cell), int(lon / self.cell)
        for i in range(ci - ki, ci + ki + 1):
            for j in range(cj - kj, cj + kj + 1):
                for r in self.g.get((i, j), ()):
                    d = hav(lat, lon, r['lat'], r['lon'])
                    if d <= radius_m:
                        yield r, d


# ------------------------------------------------------------------ text

def fold(s):
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = s.replace('&', ' and ').replace("'s ", 's ').replace('’s ', 's ')
    s = re.sub(r"['’`]", '', s)
    s = re.sub(r'[^\w\s]', ' ', s)
    return ' '.join(s.split())


PC_RE = re.compile(r'\b([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})\b', re.I)


def postcode(s):
    """UK postcode without spaces, upper case; None when absent."""
    m = PC_RE.search(s or '')
    return (m.group(1) + m.group(2)).upper() if m else None


ABBR = {'rd': 'road', 'ave': 'avenue', 'av': 'avenue', 'cres': 'crescent', 'dr': 'drive', 'ln': 'lane',
        'gdns': 'gardens', 'pde': 'parade', 'cl': 'close', 'ct': 'court', 'sq': 'square', 'tce': 'terrace',
        'st': 'street', 'hwy': 'highway'}
# French addresses (France, Brussels): 'ST' is saint, not street ('101 AV DU GENERAL DE GAULLE', 'RUE ST HONORE').
ABBR_FR = {'av': 'avenue', 'ave': 'avenue', 'bd': 'boulevard', 'bld': 'boulevard', 'bvd': 'boulevard', 'st': 'saint',
           'ste': 'sainte', 'fg': 'faubourg', 'fbg': 'faubourg', 'imp': 'impasse', 'chem': 'chemin', 'rte': 'route',
           'pl': 'place', 'sq': 'square', 'gal': 'galerie', 'mal': 'marechal', 'gen': 'general', 'pdt': 'president'}
# Applied to folded text, where '376-378', '4/9' and '12 & 14' read '376 378', '4 9', '12 and 14'.
# A letter is any letter fold() keeps, so 'ø' and 'ß' count ('Bjørnstjerne Bjørnsons gate 5').
L = r'[^\W\d_]'
NUM_STREET = re.compile(rf'^(?:unit|units|shop|kiosk|flat)?\s*(\d+)(?:bis|ter|[a-z])?(?:\s+(?:and\s+|to\s+)?\d+[a-z]?)?'
                        rf'\s+({L}(?:{L}|\s)+)$')
# Most of mainland Europe writes the number after the street: 'Myllypurontie 1', 'Mannerheimintie 12 B 5'
# (staircase B, flat 5), 'Rue Neuve 123'. Read only in those countries: in Britain 'Blue 30, Canvey Road'
# and 'Sutherland House, 1759 London Road' are a unit and a house number (12 Dec).
STREET_NUM = re.compile(rf'^({L}(?:{L}|\s)*?)\s+(\d+)(?:bis|ter|[a-z])?(?:\s+(?:and\s+|to\s+)?\d+[a-z]?)?'
                        r'(?:\s+(?:[a-z]|bte|bus|boite)(?:\s+\d+)?)?$')
NOT_STREET = {'unit', 'units', 'shop', 'kiosk', 'flat', 'suite', 'ste', 'office', 'floor', 'level', 'building',
              'block', 'apartment', 'room', 'box', 'po box', 'p o box', 'pl', 'stand', 'gate', 'platform', 'door',
              'terminal', 'kerros', 'krs', 'huone', 'talo', 'porras', 'rappu', 'plan', 'etasje', 'etage', 'bus',
              'boite', 'postbus', 'bte'}
LEAD_NUMBERS = re.compile(r'^(\d+)(?:\s(\d+))?\s')
# Countries whose addresses put the number after the street.
STREET_FIRST = {'AT', 'BE', 'CH', 'CZ', 'DE', 'DK', 'EE', 'ES', 'FI', 'HR', 'HU', 'IS', 'IT', 'LT', 'LV', 'NL', 'NO',
                'PL', 'PT', 'SE', 'SI', 'SK'}
# The country of the area being built; assemble.build() sets it. None reads addresses as Britain does.
ADDRESS_COUNTRY = {'country': None}


def address_country(country):
    ADDRESS_COUNTRY['country'] = country


def join_address(housenumber, street, country=None):
    """'12 High Street' in Britain, Ireland and France; 'Myllypurontie 1' where the street comes first."""
    parts = (street, housenumber) if country in STREET_FIRST else (housenumber, street)
    return ' '.join(x for x in parts if x) or None


def postal(seg, first, street_first):
    """True when a folded segment starts with a postcode, not a house number: five digits ('00920
    helsinki', '75001 paris') or a leading zero ('0150 oslo'); where the street comes first also
    'ddd dd' ('113 22 stockholm') and four digits after the first part ('Rue Neuve 123, 1000 Bruxelles')."""
    m = LEAD_NUMBERS.match(seg)
    if not m:
        return False
    a, b = m.groups()
    return len(a) >= 5 or a.startswith('0') or (street_first and (
        (len(a) == 3 and b is not None and len(b) == 2) or (len(a) == 4 and not first)))


def addr_key(*parts):
    """('376', 'london road') from '376-378 London Road' and similar; '1 myllypurontie' from
    'Myllypurontie 1, 00920 Helsinki' in Finland; None when no number+street."""
    country = ADDRESS_COUNTRY['country']
    segs = [fold(seg) for text in parts for seg in (text or '').split(',')]
    # Where the street comes first, its words are joined: 'Antti Korpin tie' and 'Antti Korpintie' are
    # one street in Helsinki's sources (13 Dec).
    glue = '' if country in STREET_FIRST else ' '
    abbr = ABBR_FR if country in ('FR', 'BE') else ABBR
    if country in STREET_FIRST:
        for seg in segs:
            m = STREET_NUM.match(seg)
            if m and m.group(1).strip() not in NOT_STREET:
                return m.group(2) + ' ' + glue.join(abbr.get(w, w) for w in m.group(1).split())
    for n, seg in enumerate(segs):
        m = NUM_STREET.match(seg)
        if m and not (country not in (None, 'GB') and postal(seg, n == 0, country in STREET_FIRST)):
            return m.group(1) + ' ' + glue.join(abbr.get(w, w) for w in m.group(2).split())
    return None


BARE_NUMBER = re.compile(r'\d+[a-z]?')
STREET_ONLY = re.compile(rf'{L}(?:{L}|\s)+')


def street_and_number(text):
    """(street, number), folded, from a one-line address written either way round: ('nydalsveien', '36')
    from 'Nydalsveien 36', ('rue de brabant', '130') from 'Rue De Brabant, 130', ('high street', '12') from
    '12 High Street'; (None, None) without both. For the crawl, when a place has an address but no street
    (13 Dec: Overture gives most addresses in Oslo and Brussels as one line)."""
    segs = [s for s in (fold(x) for x in (text or '').split(',')) if s]
    for i, seg in enumerate(segs):
        nxt = segs[i + 1] if i + 1 < len(segs) else ''
        if STREET_ONLY.fullmatch(seg) and BARE_NUMBER.fullmatch(nxt) and seg not in NOT_STREET:
            return seg, nxt
        m = STREET_NUM.match(seg)
        if m and m.group(1).strip() not in NOT_STREET:
            return m.group(1).strip(), m.group(2)
        m = NUM_STREET.match(seg)
        if m and not postal(seg, i == 0, True) and m.group(2).strip() not in NOT_STREET:
            return m.group(2).strip(), m.group(1)
    return None, None


# ------------------------------------------------------------------ rows

JSON_COLS = ('tags', 'extra')
COLUMNS = [
    ('ref', pa.string()), ('source', pa.string()), ('name', pa.string()), ('brand', pa.string()),
    ('brand_wikidata', pa.string()), ('lat', pa.float64()), ('lon', pa.float64()), ('precision', pa.string()),
    ('housenumber', pa.string()), ('street', pa.string()), ('postcode', pa.string()), ('city', pa.string()),
    ('address', pa.string()), ('phone', pa.string()), ('website', pa.string()), ('opening_hours', pa.string()),
    ('source_date', pa.string()), ('tags', pa.string()), ('extra', pa.string()),
]
SCHEMA = pa.schema(COLUMNS)


def row(**kw):
    """A normalised source row. tags are OSM tags; extra holds source-specific facts."""
    r = {k: None for k, _ in COLUMNS}
    r.update(kw)
    r['tags'] = r['tags'] or {}
    r['extra'] = r['extra'] or {}
    return r


def write_rows(rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = []
    for r in rows:
        o = {k: r.get(k) for k, _ in COLUMNS}
        for c in JSON_COLS:
            o[c] = json.dumps(o[c] or {}, ensure_ascii=False, sort_keys=True)
        out.append(o)
    pq.write_table(pa.Table.from_pylist(out, schema=SCHEMA), path, compression='zstd')
    return path


def read_rows(path):
    rows = pq.read_table(path).to_pylist()
    for r in rows:
        for c in JSON_COLS:
            r[c] = json.loads(r[c] or '{}')
    return rows


def write_json(obj, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=False))
    tmp.replace(path)
    return path
