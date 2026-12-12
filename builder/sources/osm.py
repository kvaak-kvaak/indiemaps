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
from builder.common import UA, actions_only, download, grow, inside, join_address, read_rows, row, write_json, write_rows

LICENCE = 'ODbL-1.0'
FILTERS = (['nwr/' + ','.join(C.POI_KEYS)] + [f'nwr/{k}=' + ','.join(sorted(C.STATIC[k])) for k in C.STATIC_KEYS]
           + [f'nwr/{p}:*' for p in C.LIFECYCLE])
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
    name = tags.get('name') or tags.get('brand') or C.UNNAMED.get(C.primary(tags))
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
# In the build workflow the prepare job (and, when it was refused, the extracts job) downloads every
# extract once; the area jobs use what they shared and never download one themselves (7 Dec: 33
# London jobs each pulling 130 MB is the load that gets runners refused).
SHARED = 'OSM_EXTRACTS_SHARED'


def published(extract):
    """Replication time of Geofabrik's newest extract (its updates/state.txt), or None."""
    from builder.common import http_get
    try:
        text = http_get(f'https://download.geofabrik.de/{extract}-updates/state.txt', timeout=30, tries=2).decode()
    except Exception:
        return None
    m = re.search(r'^timestamp=(.+)$', text, re.M)
    return m.group(1).replace('\\', '').strip() if m else None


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
    """The same features as FILTERS, for one box: tags, metadata and a centre for each, no geometry."""
    s, w, n, e = box
    keys = ''.join(f'nwr["{k}"];' for k in C.POI_KEYS)
    keys += ''.join(f'nwr["{k}"~"^({"|".join(sorted(C.STATIC[k]))})$"];' for k in C.STATIC_KEYS)
    life = '|'.join(re.escape(p) for p in C.LIFECYCLE)
    # Modest declared limits: servers queue or refuse queries that ask for more.
    return (f'[out:json][timeout:300][maxsize:536870912][bbox:{s:.6f},{w:.6f},{n:.6f},{e:.6f}];'
            f'({keys}nwr[~"^({life}):"~"."];);out center meta;')


def overpass_doc(raw):
    """(document, data timestamp) from an Overpass JSON response; raises on any error."""
    try:
        doc = json.loads(raw)
    except ValueError:
        text = raw.decode('utf-8', 'replace')
        m = re.search(r'Error</strong>:?(.*?)</p>', text, re.S)
        msg = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', m.group(1) if m else text)).strip()
        raise RuntimeError(f'Overpass: {msg[:240]!r}')
    remark = doc.get('remark') or ''
    if 'error' in remark.lower():
        raise RuntimeError('Overpass: ' + remark.strip()[:240])
    stamp = (doc.get('osm3s') or {}).get('timestamp_osm_base')
    if not stamp:
        raise RuntimeError('Overpass: no data timestamp in the response')
    return doc, stamp


def overpass_features(doc):
    """(type, feature) pairs in the shape normalize() reads; ways and relations at their centre."""
    for el in doc.get('elements', []):
        c = el if el['type'] == 'node' else (el.get('center') or {})
        if c.get('lat') is None:
            continue
        props = {'@type': el['type'], '@id': el['id'], '@timestamp': el.get('timestamp'),
                 '@version': el.get('version'), **(el.get('tags') or {})}
        yield el['type'], dict(type='Feature', properties=props,
                               geometry=dict(type='Point', coordinates=[c['lon'], c['lat']]))


def from_overpass(box, tmp):
    """Rows for the box from the first Overpass server that answers cleanly."""
    errors = []
    for url in OVERPASS:
        raw = tmp / 'overpass.json'
        try:
            subprocess.run(['curl', '-fsS', '--ipv4', '--retry', '2', '--retry-delay', '30', '--retry-all-errors',
                            '--connect-timeout', '20', '--max-time', '600', '-A', UA, '--data-urlencode', 'data@-',
                            '-o', str(raw), url], input=overpass_query(box).encode(), check=True, capture_output=True)
            doc, stamp = overpass_doc(raw.read_bytes())
        except Exception as err:
            msg = err.stderr.decode(errors='replace').strip() if isinstance(err, subprocess.CalledProcessError) else str(err)
            errors.append(f'{url.split("/")[2]}: {msg[:240]}')
            continue
        finally:
            raw.unlink(missing_ok=True)
        rows = []
        for typ, f in overpass_features(doc):
            r = normalize(f)
            if r:
                if typ != 'node':
                    r['precision'] = 'building'
                    r['extra']['position'] = 'overpass-centre'
                rows.append(r)
        return rows, dict(extract='overpass', url=url, replication=stamp, elements=len(doc.get('elements', [])),
                          **({'errors': errors} if errors else {}))
    raise RuntimeError('; '.join(errors))


def geofabrik(region, cache, failed, forced):
    """{extract: (pbf, url)} for the extracts that are fresh or downloadable; failures into failed."""
    got = {}
    for ex in region['geofabrik']:
        pbf = Path(cache) / 'osm' / (ex.replace('/', '_') + '.osm.pbf')
        if forced:
            failed[ex] = 'Overpass forced for this build'
            continue
        if os.environ.get(SHARED):
            if pbf.exists():
                got[ex] = (pbf, 'cache')
            else:
                failed[ex] = 'not downloaded by the prepare or extracts job'
            continue
        if pbf.exists():
            have = run(STAMP + [str(pbf)])
            newest = None if age_hours(have) < REFETCH_H else published(ex)
            if age_hours(have) < REFETCH_H or (newest and age_hours(have) <= age_hours(newest)):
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
    return got


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 22):
            h.update(chunk)
    return h.hexdigest()


def record(ex, pbf, url):
    """What the snapshot says about one extract."""
    return dict(extract=ex, replication=run(STAMP + [str(pbf)]), bytes=pbf.stat().st_size, sha256=sha256(pbf), url=url)


def cut(got, box, tmp, poi):
    """The box from the extracts in got, place tags only, into poi."""
    s, w, n, e = box
    parts = []
    for ex, (pbf, _) in got.items():
        part = tmp / (ex.replace('/', '_') + '.part.pbf')
        run(['osmium', 'extract', '-b', f'{w},{s},{e},{n}', '-s', 'smart', str(pbf), '-o', str(part), '--overwrite'])
        parts.append(part)
    box_pbf = tmp / 'box.pbf'
    if len(parts) > 1:
        run(['osmium', 'merge', *map(str, parts), '-o', str(box_pbf), '--overwrite'])
    else:
        parts[0].replace(box_pbf)
    run(['osmium', 'tags-filter', str(box_pbf), *FILTERS, '-o', str(poi), '--overwrite'])
    for x in parts + [box_pbf]:
        x.unlink(missing_ok=True)


def read_pbf(poi, tmp):
    run(['osmium', 'export', str(poi), '-f', 'geojsonseq', '-x', 'print_record_separator=false',
         '-a', 'type,id,timestamp,version', '-o', str(tmp / 'poi.geojsonseq'), '--overwrite'])
    rows = []
    with (tmp / 'poi.geojsonseq').open() as f:
        for line in f:
            r = normalize(json.loads(line))
            if r:
                rows.append(r)
    return rows


def from_extracts(got, box, tmp, fallback):
    """Rows and extract records from Geofabrik PBFs, through osmium."""
    extracts = [dict(record(ex, pbf, url), **({'fallback': fallback[ex]} if ex in fallback else {}))
                for ex, (pbf, url) in got.items()]
    cut(got, box, tmp, tmp / 'poi.pbf')
    return read_pbf(tmp / 'poi.pbf', tmp), extracts


# Area boxes (12 Dec): the prepare job cuts each area's box, place tags only, once per run, so an
# area job never holds a whole country's extract (Norway's is over 1 GB).
def box_paths(cache, rid):
    d = Path(cache) / 'osm' / 'box'
    return d / f'{rid}.osm.pbf', d / f'{rid}.json'


def box_meta(region, cache):
    """The area's box record when it matches the region's extracts and box, else None."""
    pbf, meta = box_paths(cache, region['id'])
    if not (pbf.exists() and meta.exists()):
        return None
    m = json.loads(meta.read_text())
    want = [round(x, 6) for x in grow(region['bbox'], region['halo_m'])]
    if [x['extract'] for x in m['extracts']] != list(region['geofabrik']) or m['box'] != want:
        return None
    return m


def cut_box(region, got, records, cache):
    """cache/osm/box/<id>.osm.pbf and .json from the region's extracts in got."""
    pbf, meta = box_paths(cache, region['id'])
    tmp = pbf.parent / f'{region["id"]}.tmp'
    tmp.mkdir(parents=True, exist_ok=True)
    box = [round(x, 6) for x in grow(region['bbox'], region['halo_m'])]
    cut({ex: got[ex] for ex in region['geofabrik']}, box, tmp, pbf)
    tmp.rmdir()
    write_json(dict(region=region['id'], box=box, extracts=[records[ex] for ex in region['geofabrik']]), meta)


def box_current(region, cache, published_at):
    """True when the area's box is as new as Geofabrik's newest extracts (no download needed)."""
    m = box_meta(region, cache)
    if not m:
        return False
    for x in m['extracts']:
        newest = published_at.get(x['extract'])
        if not newest or age_hours(x['replication']) > age_hours(newest) + 0.01:
            return False
    return True


def boxes_key(cache):
    """Cache key of the boxes on hand: saved again only when one changed."""
    metas = sorted((p.name, p.read_text()) for p in (Path(cache) / 'osm' / 'box').glob('*.json'))
    return 'osm-boxes-' + hashlib.sha1(json.dumps(metas).encode()).hexdigest()[:16]


def fetch(region, cache, out):
    """Geofabrik first; any extract missing -> Overpass for the whole box; then the last good extract."""
    actions_only()
    box = grow(region['bbox'], region['halo_m'])
    tmp = Path(out) / 'osm.tmp'
    tmp.mkdir(parents=True, exist_ok=True)
    failed = {}
    note, fallback = None, {}
    raw_rows = None
    forced = os.environ.get('OSM_VIA') == 'overpass'
    if os.environ.get(SHARED):
        # The prepare (or extracts) job cut this area's box; nothing is downloaded here.
        m = None if forced else box_meta(region, cache)
        got = {}
        if m:
            raw_rows = read_pbf(box_paths(cache, region['id'])[0], tmp)
            extracts = [dict(x, url='prepared box') for x in m['extracts']]
        else:
            failed = {ex: 'Overpass forced for this build' if forced else 'no box from the prepare or extracts job'
                      for ex in region['geofabrik']}
    else:
        got = geofabrik(region, cache, failed, forced)
    saved = Path(cache) / 'osm' / f'overpass-{region.get("id", "region")}.parquet'
    saved_meta = saved.with_suffix('.json')
    if failed:
        try:
            raw_rows, record = from_overpass(box, tmp)
            extracts = [dict(record, replaces=failed)]
            note = 'Geofabrik unavailable; Overpass used'
            write_rows(raw_rows, saved)
            write_json(record, saved_meta)
        except Exception as err:
            stale = {ex: Path(cache) / 'osm' / (ex.replace('/', '_') + '.osm.pbf') for ex in failed}
            missing = [ex for ex, p in stale.items() if not p.exists()]
            last_overpass = json.loads(saved_meta.read_text()) if saved.exists() and saved_meta.exists() else None
            extract_stamp = min((run(STAMP + [str(p)]) for p in stale.values() if p.exists()), default='')
            if last_overpass and (missing or last_overpass['replication'] > extract_stamp):
                # The last Overpass answer is newer than the last extract: use it.
                raw_rows = read_rows(saved)
                extracts = [dict(last_overpass, url='cache', replaces=failed, fallback=f'{list(failed.values())}; Overpass: {err}')]
                note = 'download failed; last good Overpass answer used'
            elif missing:
                raise RuntimeError(f'OSM: no extract for {missing}; Geofabrik: {list(failed.values())}; Overpass: {err}')
            else:
                got.update({ex: (p, 'cache') for ex, p in stale.items()})
                fallback = {ex: f'{failed[ex]}; Overpass: {err}' for ex in failed}
                note = 'download failed; last good extract used'
    if raw_rows is None:
        raw_rows, extracts = from_extracts(got, box, tmp, fallback)
    rows, seen = [], set()
    for r in raw_rows:
        if r['ref'] not in seen and inside(box, r['lat'], r['lon']):
            seen.add(r['ref'])
            # 'Myllypurontie 1' in Finland, '12 High Street' in Britain (12 Dec).
            r['address'] = join_address(r['housenumber'], r['street'], region.get('country'))
            rows.append(r)
    write_rows(rows, Path(out) / 'osm.parquet')
    for x in tmp.iterdir():
        x.unlink()
    tmp.rmdir()
    snap = dict(source='osm', licence=LICENCE, rows=len(rows), extracts=extracts,
                date=min(x['replication'] for x in extracts)[:10])
    if note:
        snap['note'] = note
    return snap
