"""Streets, places and postcodes for the app's search (decision D17): OS Open Names (roads and
settlements) and Code-Point Open (postcode units), Ordnance Survey's free open data (OGL-UK-3.0).

Search only: never a pin, never evidence, never matched with venues. They go in a table of their own
in the search database, because today's apps take every row of `places` for a venue (Android's
category buttons would show Park Road under Parks).

Both national files come from the OS Downloads API, once per release, on Actions only (about 120 MB
of zips). They become one national file of names in WGS84 that every area shares. Each area keeps the
names whose point lies inside its boundary, so each name belongs to exactly one area.
"""
import collections
import csv
import hashlib
import io
import json
import os
import zipfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from builder.common import actions_only, area_test, download, http_get, postcode

LICENCE = 'OGL-UK-3.0'
API = 'https://api.os.uk/downloads/v1/products/'
PRODUCTS = ('OpenNames', 'CodePointOpen')
# Area jobs set this: they read the file prepare made and never download.
SHARED = 'OS_NAMES_SHARED'
ATTRIBUTION = ('Ordnance Survey OS Open Names and Code-Point Open (OGL): contains OS data © Crown copyright and '
               'database right {y}; contains Royal Mail data © Royal Mail copyright and database right {y}; '
               'contains National Statistics data © Crown copyright and database right {y}')
ROADS = {'Named Road', 'Numbered Road', 'Section Of Named Road', 'Section Of Numbered Road'}
SETTLEMENTS = {'City': 'city', 'Town': 'town', 'Village': 'village', 'Hamlet': 'hamlet', 'Suburban Area': 'suburb',
               'Other Settlement': 'locality'}
# OS Open Names columns, used when the zip has no header file.
HEADER = ('ID', 'NAMES_URI', 'NAME1', 'NAME1_LANG', 'NAME2', 'NAME2_LANG', 'TYPE', 'LOCAL_TYPE', 'GEOMETRY_X',
          'GEOMETRY_Y', 'MOST_DETAIL_VIEW_RES', 'LEAST_DETAIL_VIEW_RES', 'MBR_XMIN', 'MBR_YMIN', 'MBR_XMAX', 'MBR_YMAX',
          'POSTCODE_DISTRICT', 'POSTCODE_DISTRICT_URI', 'POPULATED_PLACE', 'POPULATED_PLACE_URI', 'POPULATED_PLACE_TYPE',
          'DISTRICT_BOROUGH', 'DISTRICT_BOROUGH_URI', 'DISTRICT_BOROUGH_TYPE', 'COUNTY_UNITARY', 'COUNTY_UNITARY_URI',
          'COUNTY_UNITARY_TYPE', 'REGION', 'REGION_URI', 'COUNTRY', 'COUNTRY_URI', 'RELATED_SPATIAL_OBJECT',
          'SAME_AS_DBPEDIA', 'SAME_AS_GEONAMES')
COLUMNS = ('ref', 'kind', 'name', 'alt', 'context', 'lat', 'lon')
SCHEMA = pa.schema([(c, pa.float64() if c in ('lat', 'lon') else pa.string()) for c in COLUMNS])


def latest():
    """'OpenNames-2026-10+CodePointOpen-2026-11': each product's current release."""
    return '+'.join(f"{p}-{json.loads(http_get(API + p))['version']}" for p in PRODUCTS)


def csv_zip(product, cache):
    """The product's GB CSV zip, checked against the md5 the API lists."""
    entry = next(d for d in json.loads(http_get(API + product + '/downloads')) if d['format'] == 'CSV' and d['area'] == 'GB')
    path = download(entry['url'], Path(cache) / 'os' / 'tmp' / entry['fileName'])
    digest = hashlib.md5(path.read_bytes()).hexdigest()
    if digest != entry['md5']:
        path.unlink()
        raise IOError(f"{entry['fileName']}: md5 {digest}, the API lists {entry['md5']}")
    return path


def documentation(name):
    """A file in the zip's Doc folder (headers, code lists), wherever the folder sits."""
    return any(part.lower() == 'doc' for part in name.split('/')[:-1])


def _rows(archive, name):
    with archive.open(name) as f:
        yield from csv.reader(io.TextIOWrapper(f, encoding='utf-8-sig', newline=''))


def open_names(path):
    """(ref, kind, name, alt, context, easting, northing) for every road and settlement."""
    with zipfile.ZipFile(path) as archive:
        members = [n for n in archive.namelist() if n.lower().endswith('.csv')]
        header = next((n for n in members if 'header' in n.lower()), None)
        cols = [c.strip() for c in next(_rows(archive, header))] if header else list(HEADER)
        at = {c: i for i, c in enumerate(cols)}
        for name in members:
            if name == header or documentation(name):
                continue
            for r in _rows(archive, name):
                if len(r) < len(cols) or r[at['ID']] == 'ID':
                    continue
                g = lambda c: r[at[c]].strip()
                typ, local = g('TYPE'), g('LOCAL_TYPE')
                if typ == 'transportNetwork' and local in ROADS:
                    kind = 'road'
                    place = g('POPULATED_PLACE') or g('DISTRICT_BOROUGH') or g('COUNTY_UNITARY')
                    context = ', '.join(x for x in (place, g('POSTCODE_DISTRICT')) if x)
                elif typ == 'populatedPlace' and local in SETTLEMENTS:
                    kind = SETTLEMENTS[local]
                    context = next((x for x in (g('DISTRICT_BOROUGH'), g('COUNTY_UNITARY')) if x and x != g('NAME1')), '')
                else:
                    continue
                if not g('NAME1'):
                    continue
                yield 'osnames:' + g('ID'), kind, g('NAME1'), g('NAME2'), context, float(g('GEOMETRY_X')), float(g('GEOMETRY_Y'))


def code_point(path):
    """(ref, 'postcode', 'SS0 7LP', '', '', easting, northing) for every postcode unit with a position.
    Columns by position (Code-Point Open technical specification): postcode, positional quality,
    eastings, northings, then codes. Quality 90 means no position."""
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.lower().endswith('.csv') or documentation(name):
                continue
            for r in _rows(archive, name):
                if len(r) < 4 or not r[2].strip().isdigit() or not r[3].strip().isdigit():
                    continue
                key = postcode(r[0])
                e, n = int(r[2]), int(r[3])
                if not key or r[1].strip() == '90' or not (e and n):
                    continue
                yield 'postcode:' + key, 'postcode', key[:-3] + ' ' + key[-3:], '', '', float(e), float(n)


def to_table(rows):
    """National Grid eastings and northings to WGS84 (pyproj; Helmert, about 2 m)."""
    from pyproj import Transformer
    cols = collections.defaultdict(list)
    for r in rows:
        for c, v in zip(('ref', 'kind', 'name', 'alt', 'context', 'e', 'n'), r):
            cols[c].append(v)
    lon, lat = Transformer.from_crs('EPSG:27700', 'EPSG:4326', always_xy=True).transform(cols.pop('e'), cols.pop('n'))
    cols.update(lat=[round(float(x), 6) for x in lat], lon=[round(float(x), 6) for x in lon])
    return pa.table({c: cols[c] for c in COLUMNS}, schema=SCHEMA)


def national(cache):
    """(version, path): every road, settlement and postcode in Great Britain, one file per OS release."""
    actions_only()
    version = latest()
    path = Path(cache) / 'os' / f'GB-{version}.parquet'
    if path.exists():
        return version, path
    zips = {p: csv_zip(p, cache) for p in PRODUCTS}
    table = to_table([*open_names(zips['OpenNames']), *code_point(zips['CodePointOpen'])])
    part = path.with_suffix('.part')
    pq.write_table(table, part, compression='zstd')
    part.replace(path)
    for z in zips.values():
        z.unlink()
    return version, path


def shared(cache):
    """The newest national file prepare left in the cache."""
    files = sorted((Path(cache) / 'os').glob('GB-*.parquet'))
    if not files:
        raise FileNotFoundError('no OS names file from the prepare job')
    return files[-1].stem[3:], files[-1]


def fetch(region, cache, out):
    path = Path(out) / 'names.parquet'
    if region['country'] != 'GB':
        pq.write_table(SCHEMA.empty_table(), path)
        return dict(source='names', rows=0, note='Great Britain only')
    version, national_file = shared(cache) if os.environ.get(SHARED) else national(cache)
    rows = in_area(region, pq.read_table(national_file, filters=box(region['bbox'])).to_pylist())
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), path, compression='zstd')
    return dict(source='names', release=version, licence=LICENCE, rows=len(rows),
                by_kind=dict(collections.Counter(r['kind'] for r in rows)))


def box(bbox):
    s, w, n, e = bbox
    return [('lat', '>=', s), ('lat', '<=', n), ('lon', '>=', w), ('lon', '<=', e)]


def in_area(region, rows):
    """The names whose point is inside the area, once each. A road OS lists in several sections keeps
    one entry for each locality and postcode district. Postcodes carry the area's name as context."""
    test = area_test(region)
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: (r['kind'], r['name'], r['context'], r['ref'])):
        key = (r['kind'], r['name'].casefold(), r['context'].casefold())
        if key in seen or r['ref'] in seen or not test(r['lat'], r['lon']):
            continue
        seen.update((key, r['ref']))
        out.append(dict(r, context=r['context'] or (region['name'] if r['kind'] == 'postcode' else '')))
    return out


def read(path):
    return pq.read_table(path).to_pylist() if Path(path).exists() else []
