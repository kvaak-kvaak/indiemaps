"""App files in Fresh's per-area format, so today's Kartat builds read them (ROADMAP steps 1-4).

  <region>.pmtiles            layer 'places': map pins (status open)
  <region>-details.db.gz      indiemaps-place-details-v1: card details for open and unknown places
  <region>-search.db.gz       indiemaps-search-v1: FTS4 over the same records, and apart from them
                              the streets, places and postcodes (names, names_search; D17)
  manifest.json               Vela-style regions[] entry with hashes

Closed places are left out. Unknown status is searchable but not pinned
until the map filter layer (step 2) decides more finely.
"""
import collections
import gzip
import hashlib
import json
import math
import shutil
import sqlite3
import subprocess
import unicodedata
from pathlib import Path

from builder import categories as C

GROUP_WORDS = [(('hotel', 'hostel', 'guest_house'), 'lodging'),
               (('hospital', 'pharmacy', 'clinic', 'dentist', 'doctors'), 'health'),
               (('museum', 'theatre', 'cinema', 'attraction', 'gallery', 'castle', 'monument', 'memorial', 'ruins',
                 'fort', 'city_gate', 'manor', 'viewpoint', 'zoo', 'aquarium', 'theme_park'), 'culture'),
               (('school', 'university', 'library', 'college', 'kindergarten'), 'edu'),
               (('park', 'garden', 'playground', 'nature_reserve', 'beach'), 'park'),
               (('gym', 'fitness', 'sports', 'swimming'), 'sport'), (('fuel', 'charging_station'), 'fuel')]
FOOD = {'restaurant', 'cafe', 'fast_food', 'pub', 'bar', 'ice_cream', 'food_court', 'biergarten', 'nightclub'}
LANDMARK = {'hospital', 'university', 'museum', 'aerodrome', 'station'}
# Rarely what someone looks at a map for; offices count as these too (D28).
MINOR = {'left_luggage', 'photo_booth', 'bureau_de_change', 'studio', 'social_facility', 'car_rental', 'place',
         'memorial', 'toilets', 'atm', 'bicycle_rental', 'charging_station'}
REPEAT = .25  # what each further place of the same group loses within a cell


def category(p):
    pr = C.primary(p['tags'])
    if pr:
        return pr[1]
    return p['tags'].get('overture:category') or 'place'


def group(p):
    c = category(p)
    if c in FOOD:
        return 'food'
    for words, g in GROUP_WORDS:
        if any(w in c for w in words):
            return g
    return 'shop' if 'shop' in p['tags'] else 'default'


def browse(p):
    return {'open': 'map', 'unknown': 'search_only'}.get(p['status'])


def value(p, k):
    return (p['fields'].get(k) or {}).get('value')


def links(p):
    out = []
    site = value(p, 'website')
    if site:
        out.append(dict(kind='website', url=site))
    for m in p.get('socials', []):
        out.append(m)
    for u in p.get('menu', []):
        out.append(dict(kind='menu', url=u))
    t = p['tags']
    for kind, key in (('facebook', 'contact:facebook'), ('instagram', 'contact:instagram')):
        if t.get(key, '').startswith('https://'):
            out.append(dict(kind=kind, url=t[key]))
    return out


def feature(p):
    c, g, pos = category(p), group(p), p['position']
    landmark = int(c in LANDMARK)
    props = dict(id=p['id'], name=p['name'] or 'Unnamed place', **{'class': c.replace('_', ' ').capitalize()}, group=g,
                 icon='vela-poi-' + g, prominence=importance(p), landmark=landmark, tenant=0, mark=0,
                 src='overture', origin=pos['source'])
    for dest, src in (('brand', 'brand'), ('addr', 'address'), ('loc', 'postcode'), ('website', 'website'),
                      ('phone', 'phone'), ('hours', 'opening_hours')):
        v = value(p, src)
        if v:
            props[dest] = v
    fb = next((x['url'] for x in links(p) if x['kind'] == 'facebook'), None)
    if fb:
        props['facebook'] = fb
    return dict(type='Feature', geometry=dict(type='Point', coordinates=[pos['lon'], pos['lat']]), properties=props)


def importance(p):
    """How early a pin should show (D28): what kind of place it is, then how much is known about it."""
    c, key = category(p), (C.primary(p['tags']) or ('',))[0]
    if c in LANDMARK:
        score = 5
    elif key == 'office' or c in MINOR:
        score = 0
    else:
        score = dict(food=3, culture=3, shop=2.25, lodging=2.25, park=2).get(group(p), 1.5)
    score += .5 * bool(value(p, 'opening_hours')) + .5 * bool(value(p, 'website')) + .25 * bool(value(p, 'phone'))
    score += .5 * bool(p['tags'].get('wikidata'))
    badge = ((p.get('enrichment') or {}).get('scores') or {}).get('wilson') or 0
    return score + (1.5 if badge >= 90 else 1 if badge >= 80 else .5 if badge >= 65 else 0)


def rank(features):
    """Per-cell ranks at four sizes decide each pin's minimum zoom (Fresh's rule, limits from D28).

    Within a cell the most important place comes first, but each further place of one group counts a
    little less, so a street of restaurants still shows its shops and theatres. Returned most
    important first: the map keeps the earlier of two pins that would overlap."""
    for key, size in (('frank', .0009), ('rank', .0036), ('crank', .0144), ('xrank', .058)):
        cells = collections.defaultdict(lambda: collections.defaultdict(list))
        for f in features:
            lng, lat = f['geometry']['coordinates']
            cell = (math.floor(lat / size), math.floor(lng * math.cos(math.radians(lat)) / size))
            cells[cell][f['properties']['group']].append(f)
        for groups in cells.values():
            turns = []
            for rows in groups.values():
                rows.sort(key=lambda f: (-f['properties']['prominence'], f['properties']['id']))
                turns += [(n * REPEAT - f['properties']['prominence'], f['properties']['id'], f)
                          for n, f in enumerate(rows)]
            for n, (_, _, f) in enumerate(sorted(turns, key=lambda t: t[:2]), 1):
                f['properties'][key] = n
    for f in features:
        p = f['properties']
        z = 12 if p['landmark'] and p['xrank'] <= 3 else 14 if p['crank'] <= 8 else 15 if p['rank'] <= 8 \
            else 16 if p['rank'] <= 24 or p['frank'] <= 2 else 17
        f['tippecanoe'] = {'minzoom': z}
    return sorted(features, key=lambda f: (f['tippecanoe']['minzoom'], -f['properties']['prominence'], f['properties']['id']))


def details(p):
    pos = p['position']
    fields = {k: value(p, k) for k in ('name', 'brand', 'address', 'postcode', 'phone', 'website', 'city')}
    fields['hours'] = value(p, 'opening_hours')
    fields = {k: v for k, v in fields.items() if v}
    return dict(id=p['id'], name=p['name'], category=category(p),
                position=dict(lat=pos['lat'], lng=pos['lon'], source=pos['source'], source_id=pos['ref']),
                sources=p['sources'], source_refs=p['refs'], fields=fields, links=links(p), services=[], host=None,
                browse_status=browse(p), official_evidence=[], enrichment=p.get('enrichment'),
                status=dict(value=p['status'], open_score=p['open_score'], decided_by=p.get('decided_by')),
                aliases=[n for n in p.get('member_names', []) if n != p['name']], tags=p['tags'])


def fold(s):
    s = ''.join(c for c in unicodedata.normalize('NFD', str(s)) if not unicodedata.combining(c)).lower()
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in s).split())


def gz(path):
    body = path.read_bytes()
    packed = gzip.compress(body, mtime=0)
    target = path.with_name(path.name + '.gz')
    target.write_bytes(packed)
    return dict(file=target.name, bytes=len(packed), sha256=hashlib.sha256(packed).hexdigest(),
                uncompressed_bytes=len(body), database_sha256=hashlib.sha256(body).hexdigest())


def details_db(records, path, build_id):
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
    db.execute('CREATE TABLE place_details(id TEXT PRIMARY KEY,payload TEXT NOT NULL)')
    for r in records:
        db.execute('INSERT INTO place_details VALUES (?,?)', (r['id'], json.dumps(r, ensure_ascii=False, separators=(',', ':'))))
    for k, v in dict(schema='indiemaps-place-details-v1', build_id=build_id, records=str(len(records))).items():
        db.execute('INSERT INTO metadata VALUES (?,?)', (k, v))
    db.commit()
    assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    db.close()
    return dict(schema='indiemaps-place-details-v1', build_id=build_id, records=len(records),
                enriched_records=sum(bool(r.get('enrichment')) for r in records), **gz(path))


def search_words(r):
    """The words a details record is found by: name, aliases, address, postcode, kind, cuisine, brand,
    and the name written without spaces ('TA-KO' is found by 'ta ko' and 'tako')."""
    f, t = r['fields'], r['tags']
    e = (r.get('enrichment') or {}).get('data') or {}
    diets = ' '.join(label for key, label in (('vegetarian_friendly', 'vegetarian'), ('vegan_options', 'vegan'),
                                              ('gluten_free', 'gluten free'), ('halal', 'halal'), ('kosher', 'kosher'))
                     if e.get(key) == 'Y' or t.get(f"diet:{label.replace(' ', '_')}") in ('yes', 'only'))
    words = ' '.join(x for x in [r['name'], *r['aliases'], f.get('address', ''), f.get('postcode', ''),
                                  r['category'].replace('_', ' '), t.get('cuisine', '').replace(';', ' ').replace('_', ' '),
                                  f.get('brand', ''), e.get('cuisines', '').replace(',', ' '), diets] if x)
    return fold(words) + ' ' + fold(r['name']).replace(' ', '')


def name_words(n):
    """The words a street, place or postcode is found by: its name as written, without apostrophes
    ('St Marys'), its other-language name, and without spaces ('ss07lp', 'leighonsea')."""
    plain = n['name'].replace("'", '').replace('\u2019', '')
    words = dict.fromkeys(x for x in (fold(n['name']), fold(plain), fold(n.get('alt') or ''), fold(plain).replace(' ', '')) if x)
    return ' '.join(words)


def search_db(records, path, build_id, names=()):
    """Venues in places/search. Streets, places and postcodes in names/names_search, a table of their
    own: today's apps read every row of places as a venue, and Android's category buttons match words
    in its names (Park Road would show under Parks)."""
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
    db.execute('CREATE TABLE places(id TEXT PRIMARY KEY,name TEXT,category TEXT,lat REAL,lon REAL,address TEXT,postcode TEXT)')
    db.execute("CREATE VIRTUAL TABLE search USING fts4(words, tokenize=unicode61, prefix='2,3,4')")
    for r in sorted(records, key=lambda r: r['id']):
        f = r['fields']
        cur = db.execute('INSERT INTO places VALUES (?,?,?,?,?,?,?)', (r['id'], r['name'], r['category'], r['position']['lat'],
                                                                     r['position']['lng'], f.get('address', ''), f.get('postcode', '')))
        db.execute('INSERT INTO search(docid,words) VALUES (?,?)', (cur.lastrowid, search_words(r)))
    db.execute('CREATE TABLE names(id TEXT PRIMARY KEY,name TEXT,kind TEXT,context TEXT,lat REAL,lon REAL)')
    db.execute("CREATE VIRTUAL TABLE names_search USING fts4(words, tokenize=unicode61, prefix='2,3,4')")
    for n in sorted(names, key=lambda n: n['ref']):
        cur = db.execute('INSERT INTO names VALUES (?,?,?,?,?,?)', (n['ref'], n['name'], n['kind'], n['context'], n['lat'], n['lon']))
        db.execute('INSERT INTO names_search(docid,words) VALUES (?,?)', (cur.lastrowid, name_words(n)))
    for k, v in dict(schema='indiemaps-search-v1', build_id=build_id, records=str(len(records)), names=str(len(names))).items():
        db.execute('INSERT INTO metadata VALUES (?,?)', (k, v))
    db.execute("INSERT INTO search(search) VALUES ('optimize')")
    db.execute("INSERT INTO names_search(names_search) VALUES ('optimize')")
    db.commit()
    assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    db.close()
    return dict(schema='indiemaps-search-v1', build_id=build_id, records=len(records), names=len(names), **gz(path))


def pmtiles(features, path):
    """Tile with tippecanoe; then decode the deepest zoom and prove every pin and property survived."""
    src = path.with_suffix('.geojsonl')
    src.write_text(''.join(json.dumps(f, ensure_ascii=False, separators=(',', ':')) + '\n' for f in features))
    subprocess.run(['tippecanoe', '-q', '-o', str(path), '-l', 'places', '-f', '-pi', '-Z11', '-z17',
                    '--no-feature-limit', '--no-tile-size-limit', str(src)], check=True)
    text = subprocess.check_output(['tippecanoe-decode', '-Z17', '-z17', str(path)], text=True)
    seen, worst = set(), 0.0
    expected = {f['properties']['id']: f for f in features}
    dec, i = json.JSONDecoder(), 0
    stack = []
    while i < len(text):
        if text[i].isspace():
            i += 1
            continue
        obj, i = dec.raw_decode(text, i)
        stack.append(obj)
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            if x.get('type') == 'Feature' and 'id' in x.get('properties', {}):
                pid = x['properties']['id']
                ref = expected[pid]
                for k, v in ref['properties'].items():
                    assert x['properties'].get(k) == v, (pid, k)
                (a, b), (c, d) = x['geometry']['coordinates'], ref['geometry']['coordinates']
                worst = max(worst, 111320 * math.hypot((a - c) * math.cos(math.radians(d)), b - d))
                seen.add(pid)
            stack.extend(x.get('features', []))
    assert seen == set(expected), f'{len(set(expected) - seen)} pins missing from the deepest zoom'
    assert worst < 3, f'pin moved {worst:.1f} m'
    body = path.read_bytes()
    return dict(file=path.name, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), features=len(features),
                max_error_m=round(worst, 2))


def export(region, places, out, rev, base_url, names=()):
    """Write the app files for one region; returns the manifest entry."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    kept = [p for p in places if p['in_region'] and browse(p)]
    records = [details(p) for p in kept]
    body = json.dumps(records, sort_keys=True) + (json.dumps(sorted(names, key=lambda n: n['ref']), sort_keys=True) if names else '')
    build_id = hashlib.sha256(body.encode()).hexdigest()[:16]
    rid = region['id']
    entry = dict(id=f'indiemaps-{rid}-test', name=f"IndieMaps {region['name']} (new builder test)",
                 bbox=region['bbox'], rev=rev, build_id=build_id)
    det = details_db(records, out / f'{rid}-details.db', build_id)
    sea = search_db(records, out / f'{rid}-search.db', build_id, names)
    entry['details'] = dict(det, url=base_url + det['file'])
    entry['search'] = dict(sea, url=base_url + sea['file'])
    pins = rank([feature(p) for p in kept if browse(p) == 'map'])
    if shutil.which('tippecanoe'):
        t = pmtiles(pins, out / f'{rid}.pmtiles')
        entry.update(url=base_url + t['file'], sizeMb=round(t['bytes'] / 1e6, 3), sha256=t['sha256'], pins=t['features'])
    return entry, dict(records=len(records), pins=len(pins), by_browse=dict(collections.Counter(browse(p) for p in kept)),
                       names=dict(collections.Counter(n['kind'] for n in names)))
