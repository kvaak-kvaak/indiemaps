"""OpenStreetMap from Geofabrik extracts (ODbL). Venues, stations and closed (lifecycle) features."""
import datetime
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from shapely.geometry import shape

from builder import categories as C
from builder.common import UA, actions_only, download, grow, inside, row, write_rows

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


OVERPASS = ['https://overpass-api.de/api/interpreter', 'https://overpass.private.coffee/api/interpreter',
            'https://overpass.kumi.systems/api/interpreter']


def overpass_query(box):
    """The same features as FILTERS, for one box, with every node the ways and relations need."""
    s, w, n, e = box
    keys = ''.join(f'nwr["{k}"];' for k in C.POI_KEYS)
    life = '|'.join(re.escape(p) for p in C.LIFECYCLE)
    # Modest declared limits: servers queue or refuse queries that ask for more.
    return (f'[out:xml][timeout:300][maxsize:536870912][bbox:{s:.6f},{w:.6f},{n:.6f},{e:.6f}];'
            f'({keys}nwr["railway"~"^(station|halt)$"];nwr[~"^({life}):"~"."];);'
            '(._;>;);out meta;')


def overpass_stamp(head):
    """The data timestamp from an Overpass XML response's first bytes; raises on a runtime error."""
    text = head.decode('utf-8', 'replace')
    remark = re.search(r'<remark>(.*?)</remark>', text, re.S)
    if remark and 'error' in remark.group(1).lower():
        raise RuntimeError('Overpass: ' + remark.group(1).strip()[:300])
    m = re.search(r'osm_base="([^"]+)"', text)
    if not m:
        snippet = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', text))[:160]
        raise RuntimeError(f'Overpass: no osm_base timestamp in the response ({snippet!r})')
    return m.group(1)


def from_overpass(box, tmp):
    """Fetch the box from Overpass into a PBF carrying the data timestamp in its header."""
    raw, errors = tmp / 'overpass.osm', []
    for url in OVERPASS:
        try:
            subprocess.run(['curl', '-fsS', '--ipv4', '--retry', '3', '--retry-delay', '60', '--retry-all-errors',
                            '--max-time', '1200', '-A', UA, '--data-urlencode', 'data@-', '-o', str(raw), url],
                           input=overpass_query(box).encode(), check=True, capture_output=True)
            with raw.open('rb') as f:
                head = f.read(4096)
            with raw.open('rb') as f:
                f.seek(max(0, raw.stat().st_size - 4096))
                tail = f.read()
            stamp = overpass_stamp(head)
            overpass_stamp(tail + b' osm_base=""')  # a runtime error is reported at the end
            break
        except Exception as err:
            msg = err.stderr.decode(errors='replace').strip() if isinstance(err, subprocess.CalledProcessError) else str(err)
            errors.append(f'{url.split("/")[2]}: {msg[:200]}')
    else:
        raise RuntimeError('; '.join(errors))
    run(['osmium', 'sort', str(raw), '-o', str(tmp / 'overpass-sorted.pbf'), '--overwrite'])
    pbf = tmp / 'overpass.osm.pbf'
    run(['osmium', 'cat', str(tmp / 'overpass-sorted.pbf'), '-o', str(pbf), '--overwrite',
         f'--output-header=osmosis_replication_timestamp={stamp}'])
    for x in (raw, tmp / 'overpass-sorted.pbf'):
        x.unlink()
    return pbf, url, stamp, errors


def fetch(region, cache, out):
    actions_only()
    s, w, n, e = grow(region['bbox'], region['halo_m'])
    tmp = Path(out) / 'osm.tmp'
    tmp.mkdir(parents=True, exist_ok=True)
    # 1. Geofabrik extracts (a cached one under REFETCH_H hours old is not fetched again).
    forced = os.environ.get('OSM_VIA') == 'overpass'
    got, failed = {}, {}
    for ex in region['geofabrik']:
        pbf = Path(cache) / 'osm' / (ex.replace('/', '_') + '.osm.pbf')
        if forced:
            failed[ex] = 'Overpass forced for this build'
            continue
        if pbf.exists() and age_hours(run(STAMP + [str(pbf)])) < REFETCH_H:
            got[ex] = (pbf, 'cache')
            continue
        errors = []
        for url in mirrors(ex):
            new = pbf.with_suffix('.new')
            new.unlink(missing_ok=True)
            try:
                download(url, new).replace(pbf)
                got[ex] = (pbf, url)
                break
            except Exception as err:
                new.unlink(missing_ok=True)
                errors.append(f'{url.split("/")[2]}: {err}')
        else:
            failed[ex] = '; '.join(errors)
    # 2. Any extract missing: Overpass for the whole box replaces them all. 3. Else the last good extract.
    sources, note, fallback = [], None, {}
    if failed:
        try:
            pbf, url, stamp, errs = from_overpass([s, w, n, e], tmp)
            sources = [('overpass', pbf, url, None)]
            note = 'Geofabrik unavailable; Overpass used'
        except Exception as err:
            stale = {ex: Path(cache) / 'osm' / (ex.replace('/', '_') + '.osm.pbf') for ex in failed}
            missing = [ex for ex, p in stale.items() if not p.exists()]
            if missing:
                raise RuntimeError(f'OSM: no extract for {missing}; Geofabrik: {list(failed.values())}; Overpass: {err}')
            got.update({ex: (p, 'cache') for ex, p in stale.items()})
            note = 'download failed; last good extract used'
            fallback = {ex: f'{failed[ex]}; Overpass: {err}' for ex in failed}
    if not sources:
        sources = [(ex, pbf, url, fallback.get(ex)) for ex, (pbf, url) in got.items()]
    parts, extracts = [], []
    for ex, pbf, url, fb in sources:
        stamp = run(STAMP + [str(pbf)])
        sha = hashlib.sha256(pbf.read_bytes()).hexdigest()
        extracts.append(dict(extract=ex, replication=stamp, bytes=pbf.stat().st_size, sha256=sha, url=url,
                             **({'fallback': fb} if fb else {}),
                             **({'replaces': failed} if ex == 'overpass' else {})))
        part = tmp / (ex.replace('/', '_') + '.part.pbf')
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
    if note:
        out['note'] = note
    return out
