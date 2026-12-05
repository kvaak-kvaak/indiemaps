"""OpenStreetMap from Geofabrik extracts (ODbL). Venues, stations and closed (lifecycle) features."""
import datetime
import hashlib
import json
import subprocess
from pathlib import Path

from shapely.geometry import shape

from builder import categories as C
from builder.common import actions_only, download, grow, inside, row, write_rows

LICENCE = 'ODbL-1.0'
FILTERS = ['nwr/' + ','.join(C.POI_KEYS), 'nwr/railway=station,halt'] + [f'nwr/{p}:*' for p in C.LIFECYCLE]
TYPE = {'node': 'n', 'way': 'w', 'relation': 'r', 'n': 'n', 'w': 'w', 'r': 'r'}


def when(ts):
    if ts is None or ts == '':
        return None
    if isinstance(ts, (int, float)):
        return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date().isoformat()
    return str(ts)[:10]


def normalize(feature):
    """One osmium geojsonseq feature -> a row, or None when it is not a place."""
    p = dict(feature.get('properties') or {})
    typ, oid = p.pop('@type', None), p.pop('@id', None)
    ts, version = p.pop('@timestamp', None), p.pop('@version', None)
    tags = {k: v for k, v in p.items() if not k.startswith('@') and isinstance(v, str)}
    closed = C.lifecycle(tags)
    if not (C.is_venue(tags) or closed):
        return None
    name = tags.get('name') or tags.get('brand')
    if not name:
        return None
    g = feature.get('geometry') or {}
    if g.get('type') == 'Point':
        lon, lat = g['coordinates'][:2]
        precision = 'survey'
    else:
        try:
            pt = shape(g).representative_point()
        except Exception:
            return None
        lon, lat = pt.x, pt.y
        precision = 'building' if g.get('type') in ('Polygon', 'MultiPolygon') else 'line'
    hn, street = tags.get('addr:housenumber'), tags.get('addr:street')
    return row(
        ref=f'osm:{TYPE.get(str(typ), str(typ))}{oid}', source='osm', name=name,
        brand=tags.get('brand'), brand_wikidata=tags.get('brand:wikidata'), lat=lat, lon=lon, precision=precision,
        housenumber=hn, street=street, postcode=tags.get('addr:postcode'), city=tags.get('addr:city'),
        address=' '.join(x for x in (hn, street) if x) or None,
        phone=tags.get('phone') or tags.get('contact:phone'),
        website=tags.get('website') or tags.get('contact:website'),
        opening_hours=tags.get('opening_hours'), source_date=when(ts), tags=tags,
        extra={k: v for k, v in dict(version=version, lifecycle=closed, fhrs_id=tags.get('fhrs:id'),
                                     check_date=tags.get('check_date') or tags.get('survey:date')).items() if v},
    )


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()


STAMP = ['osmium', 'fileinfo', '-g', 'header.option.osmosis_replication_timestamp']
REFETCH_H = 20   # Geofabrik updates daily; a younger cached extract is not fetched again.


def mirrors(extract):
    """Download URLs for a Geofabrik extract path, tried in order. openstreetmap.fr has no UK
    extracts (checked 5 Dec); the next fallback to add is Overpass for the region's box."""
    return [f'https://download.geofabrik.de/{extract}-latest.osm.pbf']


def age_hours(stamp, now=None):
    try:
        t = datetime.datetime.fromisoformat(stamp.strip().replace('Z', '+00:00'))
    except ValueError:
        return float('inf')
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return (now - t).total_seconds() / 3600


def fetch(region, cache, out):
    actions_only()
    s, w, n, e = grow(region['bbox'], region['halo_m'])
    tmp = Path(out) / 'osm.tmp'
    tmp.mkdir(parents=True, exist_ok=True)
    parts, extracts = [], []
    for ex in region['geofabrik']:
        pbf = Path(cache) / 'osm' / (ex.replace('/', '_') + '.osm.pbf')
        fallback = got = None
        if pbf.exists() and age_hours(run(STAMP + [str(pbf)])) < REFETCH_H:
            got = 'cache'
        else:
            errors = []
            for url in mirrors(ex):
                new = pbf.with_suffix('.new')
                new.unlink(missing_ok=True)
                try:
                    download(url, new).replace(pbf)
                    got = url
                    break
                except Exception as err:
                    new.unlink(missing_ok=True)
                    errors.append(f'{url.split("/")[2]}: {err}')
            if got is None:
                # Every mirror failed: keep the last good extract, and the report says so (PLAN 5.1).
                if not pbf.exists():
                    raise RuntimeError('; '.join(errors))
                fallback = '; '.join(errors)
        stamp = run(STAMP + [str(pbf)])
        sha = hashlib.sha256(pbf.read_bytes()).hexdigest()
        extracts.append(dict(extract=ex, replication=stamp, bytes=pbf.stat().st_size, sha256=sha, url=got,
                             **({'fallback': fallback} if fallback else {})))
        part = tmp / (ex.replace('/', '_') + '.pbf')
        run(['osmium', 'extract', '-b', f'{w},{s},{e},{n}', '-s', 'smart', str(pbf), '-o', str(part), '--overwrite'])
        parts.append(part)
    box = tmp / 'box.pbf'
    if len(parts) > 1:
        run(['osmium', 'merge', *map(str, parts), '-o', str(box), '--overwrite'])
    else:
        parts[0].replace(box)
    run(['osmium', 'tags-filter', str(box), *FILTERS, '-o', str(tmp / 'poi.pbf'), '--overwrite'])
    run(['osmium', 'export', str(tmp / 'poi.pbf'), '-f', 'geojsonseq', '-x', 'print_record_separator=false',
         '-a', 'type,id,timestamp,version', '-o', str(tmp / 'poi.geojsonseq'), '--overwrite'])
    rows, seen = [], set()
    with (tmp / 'poi.geojsonseq').open() as f:
        for line in f:
            r = normalize(json.loads(line))
            if r and r['ref'] not in seen and inside([s, w, n, e], r['lat'], r['lon']):
                seen.add(r['ref'])
                rows.append(r)
    write_rows(rows, Path(out) / 'osm.parquet')
    for x in tmp.iterdir():
        x.unlink()
    tmp.rmdir()
    out = dict(source='osm', licence=LICENCE, rows=len(rows), extracts=extracts,
               date=min(x['replication'] for x in extracts)[:10])
    if any('fallback' in x for x in extracts):
        out['note'] = 'download failed; last good extract used'
    return out
