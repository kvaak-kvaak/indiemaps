"""Chains' own branch lists that AllThePlaces lacks or misses: Finland first, from Fresh (13 Dec).

Fresh harvested these in October 2026 and they are the archive below, pinned by sha256
(a release of this repository, so the build's Actions can read it):
- S-Etukortti: the S-Group's public list of its own and partner premises (shops, ABC stations,
  restaurants, opticians, dentists...), with Fresh's category rules on each record;
- Raflaamo and Restel: the two big restaurant groups' venue lists;
- store locators: Tokmanni, K-Rauta, Puuilo, Rusta, Kappahl, Motonet, Biltema, XXL, Budget Sport;
- restaurant chains: Espresso House, Picnic, Friends & Brgrs, Pancho Villa, Fazer Cafe.
A row here is a chain's own listing of a branch, read like AllThePlaces: the same matcher links it,
an unmatched venue becomes a place, and its age sets its weight (evidence.py). Rows Fresh held for
review (S-Etukortti records without a sure category) only add to places they match.
Fresh decided S-Etukortti hours are dated weeks, not standing hours, so they are not used.
"""
import hashlib
import html
import json
import re
import tarfile
from pathlib import Path

from builder import categories as C
from builder.common import download, grow, inside, row, write_rows

LICENCE = 'Chains\' own public listings, harvested by IndieMaps (Fresh), October 2026'
ARCHIVES = {
    # Fresh's finland-official-inputs-2026-10-14-v1 without its review folder (the user's reviewed matches).
    'FI': dict(url='https://github.com/kvaak-kvaak/indiemaps/releases/download/chains-fi-2026-10-14/chains-fi-2026-10-14.tar.gz',
               sha256='fb6eb3c9c43382f70834f5232979c492e632836dafca86535aeb91269c94176f', date='2026-10-14'),
}
# S-Etukortti categories (Fresh's s-etukortti-v1) as OSM tags, where Fresh's rule gave none.
CATEGORY_TAGS = {
    'supermarket': {'shop': 'supermarket'}, 'convenience_store': {'shop': 'convenience'},
    'department_store': {'shop': 'department_store'}, 'service_station': {'amenity': 'fuel'},
    'car_wash': {'amenity': 'car_wash'}, 'restaurant': {'amenity': 'restaurant'}, 'fast_food': {'amenity': 'fast_food'},
    'cafe': {'amenity': 'cafe'}, 'bar': {'amenity': 'bar'}, 'pub': {'amenity': 'pub'}, 'hotel': {'tourism': 'hotel'},
    'pharmacy': {'amenity': 'pharmacy'}, 'optician': {'shop': 'optician'}, 'dentist': {'amenity': 'dentist'},
    'cosmetics': {'shop': 'cosmetics'}, 'funeral_director': {'shop': 'funeral_directors'},
    'insurance': {'office': 'insurance'}, 'legal_services': {'office': 'lawyer'}, 'eye_clinic': {'amenity': 'clinic'},
    'banking_financial_services': {'office': 'financial'}, 'hardware': {'shop': 'hardware'},
    'clothes': {'shop': 'clothes'}, 'sports': {'shop': 'sports'},
}
# The store locators say only 'shop' for most brands.
BRAND_TAGS = {
    'Tokmanni': {'shop': 'variety_store'}, 'Puuilo': {'shop': 'variety_store'}, 'Rusta': {'shop': 'variety_store'},
    'Motonet': {'shop': 'doityourself'}, 'Biltema': {'shop': 'doityourself'}, 'K-Rauta': {'shop': 'doityourself'},
    'Kappahl': {'shop': 'clothes'}, 'XXL': {'shop': 'sports'}, 'Budget Sport': {'shop': 'sports'},
    'Espresso House': {'amenity': 'cafe'}, 'Fazer Café': {'amenity': 'cafe'}, 'Picnic': {'amenity': 'cafe'},
    'Friends & Brgrs': {'amenity': 'fast_food'}, 'Pancho Villa': {'amenity': 'restaurant'},
}
# S-Group brands at the start of an S-Etukortti name.
S_BRANDS = ('Prisma', 'S-market', 'Sale', 'Alepa', 'Food Market Herkku', 'Sokos', 'Emotion', 'ABC', 'Hesburger',
            'Kotipizza', 'Rosso', 'Amarillo', 'Fransmanni', 'Coffee House', 'Presto', 'Picnic', 'Sokos Hotel',
            'Original Sokos Hotel', 'Solo Sokos Hotel', 'Radisson Blu', 'Holiday Club', 'Oral Hammaslääkärit',
            'Instru optiikka', 'Lähiapteekki')
ENGLISH_DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
FINNISH_DAYS = ('maanantai', 'tiistai', 'keskiviikko', 'torstai', 'perjantai', 'lauantai', 'sunnuntai')
OSM_DAYS = ('Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su')
SPAN = re.compile(r'^\s*(\d{1,2})[:.](\d{2})(?::\d{2})?\s*[-–]\s*(\d{1,2})[:.](\d{2})(?::\d{2})?\s*$')
CLOSED = {'suljettu', 'stängt', 'closed', ''}
FUEL = re.compile(r'(?i)\b(?:95 E10|98 E5|diesel|E85)\b')
# Raflaamo lists a venue's meeting and party rooms, catering and the like as venues of their own.
NOT_A_VENUE = re.compile(r'(?i)\b(?:kokous|juhla|kabinet|pitopalvelu|catering|tilaisuu|tilausravintola|terassi\b|sauna(?:t|tilat)\b)')


def span(text):
    """'10:30 - 21:00' -> '10:30-21:00'; None for closed; False when it can't be read."""
    t = str(text if text is not None else '').strip()
    if t.lower() in CLOSED:
        return None
    m = SPAN.match(t)
    if not m:
        return False
    h1, m1, h2, m2 = (int(x) for x in m.groups())
    if h1 > 24 or h2 > 24 or m1 > 59 or m2 > 59:
        return False
    return f'{h1:02d}:{m1:02d}-{h2:02d}:{m2:02d}'


def week(days):
    """OSM opening_hours from seven day texts, Monday first; None when any day can't be read or all are closed."""
    spans = [span(d) for d in days]
    if any(s is False for s in spans) or not any(spans):
        return None
    parts, i = [], 0
    while i < 7:
        j = i
        while j + 1 < 7 and spans[j + 1] == spans[i]:
            j += 1
        if spans[i]:
            days_ = OSM_DAYS[i] if i == j else f'{OSM_DAYS[i]},{OSM_DAYS[j]}' if j == i + 1 else f'{OSM_DAYS[i]}-{OSM_DAYS[j]}'
            parts.append(f'{days_} {spans[i]}')
        i = j + 1
    return '; '.join(parts)


def canonical(url):
    return str(url or '').split('/sivu/')[0].rstrip('/').lower()


def address_parts(value, postcode=None, city=None):
    """(street, postcode, city) from the forms the lists use: 'Tikkurilantie 46, 01300, Vantaa';
    'Kantelettarentie 1 (2. krs) 00420 Helsinki <br />Ma-Pe 8-21' (Tokmanni); 'Asematunneli  Helsinki,
    Uusimaa 00100' (Picnic); a schema.org PostalAddress (K-Rauta)."""
    if isinstance(value, dict):
        loc = value.get('addressLocality')
        return (value.get('streetAddress') or None, postcode or value.get('postalCode'),
                city or (loc.title() if loc and loc.isupper() else loc))
    text = re.split(r'(?i)<br\s*/?>', html.unescape(str(value or '')))[0]
    text = re.sub(r'<[^>]+>', ' ', text)
    street = None
    for seg in (x.strip() for x in text.split(',')):
        if not seg:
            continue
        parts = re.split(r'\s{2,}', seg)
        m = re.search(r'(?<!\d)(\d{5})(?!\d)', seg)
        if m:
            postcode = postcode or m.group(1)
            before, after = seg[:m.start()].strip(), seg[m.end():].strip()
            if street is None and before and re.search(r'\d', before):
                street = before
            city = city or after or None
        elif street is None:
            street = parts[0]
            if len(parts) > 1:
                city = city or parts[-1]
        elif not city:
            city = parts[-1] if not re.search(r'\d', parts[-1]) else None
    if street:
        street = ' '.join(re.sub(r'\s*\([^)]*\)', '', street).split()) or None
    return street, postcode, ' '.join(city.split()) if city else None


def make(source, rid, name, lat, lon, date, tags, brand=None, branch=None, address=None, postcode=None, city=None,
         phone=None, website=None, hours=None, match_only=False, **extra):
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    name = ' '.join(html.unescape(str(name or '')).split())
    if not name or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    tags = dict(tags or {})
    tags['name'] = name
    if brand:
        tags['brand'] = brand
    street, postcode, city = address_parts(address, postcode, city)
    extra = {k: v for k, v in dict(extra, list=source, branch=branch, match_only=match_only or None).items() if v}
    return row(ref=f'chain:{source}/{rid}', source='chain', name=name, brand=brand, lat=lat, lon=lon, precision='brand',
               street=None, postcode=postcode, city=city, address=street, phone=phone or None, website=website or None,
               opening_hours=hours, source_date=date, tags=tags, extra=extra)


def s_brand(name):
    for b in sorted(S_BRANDS, key=len, reverse=True):
        if name == b or name.startswith(b + ' '):
            return b
    return None


def s_etukortti(records, date, raflaamo_urls=frozenset()):
    """Venues only; services in a host (in-store banking, charging points, a breakfast room) are not places.
    Fresh held records without a sure category for review: here they only add to places they match,
    unless Raflaamo lists the same venue page, which makes it a restaurant, bar or cafe."""
    out = []
    for r in records:
        cl = r.get('classification') or {}
        if cl.get('record_kind') != 'venue' or NOT_A_VENUE.search(r['name']):
            continue
        tags = dict(cl.get('osm_tags') or {}) or dict(CATEGORY_TAGS.get(r.get('category'), {}))
        if cl.get('rule') == 'abc_station_provider':
            tags = {'amenity': 'fuel'}
        on_raflaamo = canonical(r.get('url')) in raflaamo_urls
        # Fresh held ABC stations for review; one whose services list fuel grades is a fuel station.
        sure = on_raflaamo or (cl.get('rule') == 'abc_station_provider' and any(
            FUEL.search(str((x.get('serviceType') or {}).get('name') or x.get('name') or '')) for x in r.get('services') or []))
        if on_raflaamo and not tags:
            tags = {'amenity': 'restaurant'}
        brand = 'ABC' if cl.get('rule') == 'abc_station_provider' else s_brand(r['name'])
        out.append(make('s_etukortti', r['id'].split(':', 1)[-1], r['name'], r.get('lat'), r.get('lng'), date, tags,
                        brand=brand, address=r.get('address'), postcode=r.get('postcode'), city=r.get('city'),
                        phone=r.get('phone'), website=r.get('url'), category=r.get('category'),
                        match_only=not tags or (bool(cl.get('needs_review')) and not sure)))
    return out


def raflaamo_urls(records):
    return {canonical(r['url']) for r in records if '/sivu/' not in r['url'] and not NOT_A_VENUE.search(r['name'])}


def raflaamo(records, date, s_urls):
    """One row per venue page; '/sivu/' pages are a venue's subpages. A venue S-Etukortti lists too is
    its S-Etukortti row (with the address and kind), not a second one."""
    out, seen = [], set(s_urls)
    for r in records:
        u = canonical(r['url'])
        if '/sivu/' in r['url'] or u in seen or NOT_A_VENUE.search(r['name']):
            continue
        seen.add(u)
        out.append(make('raflaamo', u.rsplit('/', 1)[-1], r['name'], r.get('lat'), r.get('lng'), date,
                        {'amenity': 'restaurant'}, city=(r.get('city') or '').title() or None, website=r['url']))
    return out


def restel(records, date):
    out = []
    for r in records:
        h = r.get('hours') or {}
        if h.get('temporarily_closed_until'):
            continue
        name = r['name']
        tags = {'amenity': 'fast_food'} if re.match(r'(?i)(taco bell|burger king|rax)\b', name) else {'amenity': 'restaurant'}
        out.append(make('restel', r['id'].split(':', 1)[-1], name, r.get('lat'), r.get('lng'), (r.get('modified') or date)[:10],
                        tags, address=r.get('address'), postcode=r.get('postcode'), city=r.get('city'),
                        phone=r.get('phone'), website=r.get('url'), hours=week([h.get(d) for d in ENGLISH_DAYS])))
    return out


def locators(records, date):
    out = []
    for r in records:
        brand = r['brand']
        tags = BRAND_TAGS.get(brand) or CATEGORY_TAGS.get(r.get('category')) or {}
        out.append(make('locator', r['id'].split(':', 1)[-1], brand, r.get('lat'), r.get('lng'), date, tags,
                        brand=brand, branch=r.get('name'), address=r.get('address'), match_only=not tags))
    return out


def restaurant_chains(records, date):
    """Espresso House, Picnic, Friends & Brgrs; Pancho Villa and Fazer Cafe. Rows without coordinates are skipped."""
    out = []
    for r in records:
        if r.get('map_eligible') is False or r.get('has_coordinates') is False:
            continue
        brand = r.get('brand')
        tags = BRAND_TAGS.get(brand) or CATEGORY_TAGS.get(r.get('category')) or {'amenity': 'restaurant'}
        h = r.get('hours')
        hours = None
        if isinstance(h, list):  # [{weekDay: 'Maanantai', openFrom, openTo}]
            by = {str(d.get('weekDay', '')).lower(): f"{d.get('openFrom', '')}-{d.get('openTo', '')}" for d in h}
            hours = week([by.get(d, '') for d in FINNISH_DAYS]) if len(by) == 7 else None
        elif isinstance(h, dict):
            hours = week([h.get(d, '') for d in FINNISH_DAYS]) if all(d in h for d in FINNISH_DAYS) else None
        out.append(make('restaurant_chain', r['id'].split(':', 1)[-1], r['name'], r.get('lat'), r.get('lng'), date, tags,
                        brand=brand, address=r.get('address'), postcode=r.get('postcode'), city=r.get('city'),
                        phone=r.get('phone'), website=r.get('url'), hours=hours))
    return out


def read_archive(path, date):
    """All rows from Fresh's official-inputs archive."""
    with tarfile.open(path) as t:
        def load(name):
            return json.load(t.extractfile(name))

        def fetched(name, default):
            try:
                return (load(name).get('fetched_at') or default)[:10]
            except KeyError:
                return default
        s = load('chains_fi/s-etukortti-finland/normalized.json')
        rf = load('chains_fi/raflaamo.json')
        s_kept = s_etukortti(s, fetched('chains_fi/s-etukortti-finland/meta.json', date), raflaamo_urls(rf))
        s_urls = {canonical(r['website']) for r in s_kept if r}
        rows = (s_kept + raflaamo(rf, fetched('chains_fi/raflaamo.meta.json', date), s_urls)
                + restel(load('chains_fi/restel.json'), fetched('chains_fi/restel.meta.json', date))
                + locators(load('chains_fi/official-locator-samples/normalized.json'), date)
                + restaurant_chains(load('chains_fi/restaurant-official/normalized.json')
                                    + load('chains_fi/chain-expansion/normalized.json'), date))
    return [r for r in rows if r]


def archive(cache, spec):
    path = Path(cache) / 'chain' / f"{spec['sha256'][:16]}.tar.gz"
    if not path.exists():
        download(spec['url'], path)
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != spec['sha256']:
        path.unlink()
        raise RuntimeError(f"chain archive sha256 {got} is not the pinned {spec['sha256']}")
    return path


def fetch(region, cache, out):
    spec = ARCHIVES.get(region['country'])
    if not spec:
        return dict(source='chain', rows=0, note='no chain lists for this country yet')
    box = grow(region['bbox'], region['halo_m'])
    rows = [r for r in read_archive(archive(cache, spec), spec['date']) if inside(box, r['lat'], r['lon'])]
    held = [r for r in rows if not C.is_venue(r['tags']) and not r['extra'].get('match_only')]
    rows = [r for r in rows if C.is_venue(r['tags']) or r['extra'].get('match_only')]
    write_rows(rows, Path(out) / 'chain.parquet')
    lists = {}
    for r in rows:
        lists[r['extra']['list']] = lists.get(r['extra']['list'], 0) + 1
    return dict(source='chain', licence=LICENCE, rows=len(rows), lists=lists, not_venues=len(held),
                match_only=sum(1 for r in rows if r['extra'].get('match_only')), date=spec['date'],
                archive=spec['url'], sha256=spec['sha256'])
