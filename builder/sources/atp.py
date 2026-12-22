"""AllThePlaces (CC0): chain branches from the newest run, one national file per run."""
import collections
import json
import re
import zipfile
from pathlib import Path

from builder import categories as C
from builder.common import actions_only, download, grow, http_get, inside, join_address, read_rows, row, write_json, write_rows

LICENCE = 'CC0-1.0'
POINT = re.compile(rb'"type":\s*"Point",\s*"coordinates":\s*\[(-?[\d.]+),\s*(-?[\d.]+)\]')
COLLECTED = re.compile(rb'"spider:collection_time":\s*"(\d{4}-\d{2}-\d{2})')
LINEAGE = re.compile(rb'"(S_ATP_[A-Z_]+)"')
SPIDER = re.compile(rb'"@spider":\s*"([^"]+)"')
# (south, north, west, east); a feature also needs addr:country to agree when it has one.
COUNTRY_BOX = {'GB': (49.8, 61.0, -8.7, 2.0), 'FI': (59.5, 70.2, 19.0, 31.6), 'SE': (55.0, 69.1, 10.9, 24.2),
               'NO': (57.9, 71.3, 4.4, 31.2), 'BE': (49.4, 51.6, 2.5, 6.5), 'FR': (41.3, 51.2, -5.3, 9.7),
               'IE': (51.4, 55.5, -10.7, -5.9)}
KEEP_LINEAGE = {'S_ATP_BRANDS', None}
SKIP_TAGS = ('ref', 'nsi_id', 'branch')
BRAND_HOST_MIN = 5     # a website host is a brand's when it serves at least this many branches nationally...
BRAND_HOST_SHARE = 0.9  # ...and nearly all of them carry one brand (booking platforms carry many)


def site_host(url):
    """'example.co.uk' from a website, without scheme or www."""
    u = (url or '').strip().lower()
    u = u.split('://', 1)[1] if '://' in u else u
    h = u.split('/', 1)[0].split('?', 1)[0].split(':', 1)[0]
    return h[4:] if h.startswith('www.') else h


def host_candidates(url):
    """The host and, for a subdomain, its parent: stores.brand.com also tries brand.com."""
    h = site_host(url)
    if not h:
        return []
    parts = h.split('.')
    second_level = len(parts) == 3 and parts[-2] in ('co', 'org', 'ac', 'gov', 'ltd', 'plc', 'me', 'net')
    return [h, '.'.join(parts[1:])] if len(parts) >= 3 and not second_level else [h]


def brand_hosts(national_rows, region_rows):
    """{host: {brand, national, here}} for websites that belong to one chain in AllThePlaces."""
    brands = collections.defaultdict(collections.Counter)
    for r in national_rows:
        h = site_host(r.get('website'))
        if h:
            brands[h][r.get('brand') or r.get('name')] += 1
    here = collections.Counter(site_host(r.get('website')) for r in region_rows)
    out = {}
    for h, c in brands.items():
        n = sum(c.values())
        brand, top = c.most_common(1)[0]
        if n >= BRAND_HOST_MIN and brand and top / n >= BRAND_HOST_SHARE:
            out[h] = dict(brand=brand, national=n, here=here[h])
    return out


def normalize(props, lat, lon, spider, collected):
    name = props.get('name') or props.get('brand')
    if not name:
        return None
    tags = {k: v for k, v in props.items()
            if isinstance(v, str) and not k.startswith(('@', 'spider', 'atp:')) and k not in SKIP_TAGS}
    tags['name'] = name
    hn, street = props.get('addr:housenumber'), props.get('addr:street')
    address = props.get('addr:street_address') or ' '.join(x for x in (hn, street) if x) or props.get('addr:full')
    ref = props.get('ref') or f'{lat:.6f},{lon:.6f}'
    return row(
        ref=f'atp:{spider}/{ref}', source='atp', name=name, brand=props.get('brand'),
        brand_wikidata=props.get('brand:wikidata'), lat=lat, lon=lon, precision='brand',
        housenumber=hn, street=street, postcode=props.get('addr:postcode'), city=props.get('addr:city'),
        address=address or None, phone=props.get('phone'), website=props.get('website'),
        opening_hours=props.get('opening_hours'), source_date=collected, tags=tags,
        extra={k: v for k, v in dict(spider=spider, branch=props.get('branch')).items() if v},
    )


def feature_props(line):
    """Properties of one feature line ('{...},' or the last '{...}]}'), or None."""
    text = line.strip().rstrip(b',')
    for candidate in (text, text[:-2] if text.endswith(b']}') else None):
        if candidate:
            try:
                return json.loads(candidate).get('properties') or {}
            except ValueError:
                pass
    return None


def read_zip(path, countries):
    """{country: (rows, ledger)} from a run's output.zip, in one pass."""
    countries = [countries] if isinstance(countries, str) else list(countries)
    out = {c: ([], {}) for c in countries}
    with zipfile.ZipFile(path) as z:
        for member in z.namelist():
            if not member.endswith('.geojson'):
                continue
            spider = Path(member).stem
            with z.open(member) as f:
                head = f.readline()
                m = LINEAGE.search(head)
                lineage = m.group(1).decode() if m else None
                m = COLLECTED.search(head)
                collected = m.group(1).decode() if m else None
                m = SPIDER.search(head)
                spider = m.group(1).decode() if m else spider
                kept = dict.fromkeys(countries, 0)
                total = 0
                for line in f:
                    m = POINT.search(line)
                    if not m:
                        continue
                    total += 1
                    lon, lat = float(m.group(1)), float(m.group(2))
                    here = [c for c in countries if COUNTRY_BOX[c][0] < lat < COUNTRY_BOX[c][1]
                            and COUNTRY_BOX[c][2] < lon < COUNTRY_BOX[c][3]]
                    if not here:
                        continue
                    props = feature_props(line)
                    if props is None:
                        continue
                    said = str(props.get('addr:country') or '').upper()
                    for c in here:
                        if said and said not in (c, 'UK' if c == 'GB' else c):
                            continue
                        if lineage not in KEEP_LINEAGE:
                            kept[c] += 1
                            continue
                        r = normalize(props, lat, lon, spider, collected)
                        if r:
                            out[c][0].append(r)
                            kept[c] += 1
                for c, n in kept.items():
                    if n:
                        out[c][1][spider] = dict(lineage=lineage, collected=collected, in_country=n, features=total)
    return out


def latest_run():
    try:
        return json.loads(http_get('https://data.alltheplaces.xyz/runs/latest.json'))['run_id']
    except Exception:
        page = http_get('https://data.alltheplaces.xyz/runs/latest/info_embed.html').decode('utf-8', 'replace')
        runs = sorted(set(re.findall(r'\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}', page)))
        if not runs:
            raise
        return runs[-1]


def nationals(cache, countries, run=None):
    """One download of the run's output.zip for every country not yet on hand: {country: path}."""
    actions_only()
    run = run or latest_run()
    paths = {c: Path(cache) / 'atp' / f'{c}-{run}.parquet' for c in countries}
    todo = [c for c, p in paths.items() if not p.exists()]
    if todo:
        z = download(f'https://alltheplaces-data.openaddresses.io/runs/{run}/output.zip', Path(cache) / 'atp' / f'{run}.zip')
        for c, (rows, ledger) in read_zip(z, todo).items():
            write_rows(rows, paths[c])
            write_json(dict(run=run, country=c, spiders=ledger), paths[c].with_suffix('.ledger.json'))
        z.unlink()
    return run, paths


def national(cache, country, run=None):
    run, paths = nationals(cache, [country], run)
    return run, paths[country]


def fetch(region, cache, out):
    run, path = national(cache, region['country'])
    box = grow(region['bbox'], region['halo_m'])
    national_rows = read_rows(path)
    inbox = [r for r in national_rows if inside(box, r['lat'], r['lon'])]
    hosts = brand_hosts(national_rows, inbox)
    write_json(hosts, Path(out) / 'atp-hosts.json')
    # Bike-share feeds list dockless parking zones as stations; city bikes come from OSM (D26).
    rows = [r for r in inbox if C.is_venue(r['tags']) and not C.search_only(r['tags'])]
    for r in rows:
        # The cached national file joined number and street British-style; a spider's own street
        # address or full address stays as the brand wrote it (12 Dec).
        if r['housenumber'] and r['street'] and r['address'] == f"{r['housenumber']} {r['street']}":
            r['address'] = join_address(r['housenumber'], r['street'], region['country'])
    skipped = collections.Counter(next((f'{k}={r["tags"][k]}' for k in C.POI_KEYS if r['tags'].get(k)), 'none')
                                  for r in inbox if not C.is_venue(r['tags']) or C.search_only(r['tags']))
    write_rows(rows, Path(out) / 'atp.parquet')
    ledger = json.loads(path.with_suffix('.ledger.json').read_text())
    spiders = collections.Counter(r['extra'].get('spider') for r in rows)
    return dict(source='atp', licence=LICENCE, run=run, rows=len(rows), spiders_in_region=dict(spiders),
                spiders_in_country=len(ledger['spiders']), not_venues=dict(skipped.most_common(15)), date=run[:10],
                brand_hosts=len(hosts))
