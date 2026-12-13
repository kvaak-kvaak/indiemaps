"""Helsinki's Service Map (api.hel.fi/servicemap/v2, CC BY 4.0, keyless): restaurants, cafes and bars.

From OG (scripts/pack/servicemap.py, Sept 2026). The private venues come from MyHelsinki, which the
city re-imports daily (every unit's last_modified_time is recent, so it dates nothing); being listed
is the evidence. Like the food register in Britain it confirms places and never places one itself,
apart from confirming a low-confidence Overture listing on the same spot (assemble.py, D23).
Hours are Finnish free text, read conservatively (OG's parser); dated exceptions are skipped.
"""
import json
import re
import time
from pathlib import Path

from builder.common import actions_only, grow, http_get, inside, row, write_rows

LICENCE = 'CC-BY-4.0'
ATTRIBUTION = 'City of Helsinki Service Map (CC BY 4.0)'
BASE = 'https://api.hel.fi/servicemap/v2'
# Service ids -> tags, most specific first. Institutional catering (schools, care homes, staff
# canteens) sits under other services and stays out.
SERVICES = {577: {'amenity': 'restaurant'}, 239: {'amenity': 'cafe'}, 869: {'amenity': 'bar'}, 919: {'amenity': 'pub'}}
# The municipalities whose Service Map an area reads (the capital region shares one map).
MUNICIPALITIES = {'helsinki': ('helsinki',), 'espoo': ('espoo',), 'vantaa': ('vantaa',), 'kauniainen': ('kauniainen',)}
FI_DAYS = {'ma': 'Mo', 'ti': 'Tu', 'ke': 'We', 'to': 'Th', 'pe': 'Fr', 'la': 'Sa', 'su': 'Su'}
ORDER = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']
PAUSE = 0.5   # seconds between requests


def pick(d):
    """A multilingual field: Finnish, then English, then Swedish."""
    if isinstance(d, dict):
        return (d.get('fi') or d.get('en') or d.get('sv') or '').strip()
    return d.strip() if isinstance(d, str) else ''


def parse_fi_hours(text):
    """Finnish free-text hours -> OSM opening_hours, or '' when it can't be read (OG's parser).
    'ma-pe 11.30-2.00', 'su suljettu', split shifts on continuation lines, '0.00' -> 24:00.
    Date-bound lines (Aikajakso, 1.12.2026) and reservation-only notes are skipped, never invented."""
    text = (text or '').replace('\xa0', ' ')
    table, cur_days = {}, []
    for line in text.splitlines():
        line = line.strip('–-• \t')
        if not line:
            continue
        if re.search(r'\d{1,2}\.\d{1,2}\.\d{4}|aikajakso', line, re.I):
            cur_days = []
            continue
        if re.search(r'varauksella|tilauksesta|sopimuksen mukaan', line, re.I) and not re.search(r'\d{1,2}[.:]\d{2}', line):
            cur_days = []
            continue
        dm = re.match(r'(ma|ti|ke|to|pe|la|su)(?:\s*[-–]\s*(ma|ti|ke|to|pe|la|su))?\b\s*(.*)$', line, re.I)
        if dm:
            i = ORDER.index(FI_DAYS[dm.group(1).lower()])
            j = ORDER.index(FI_DAYS[(dm.group(2) or dm.group(1)).lower()])
            cur_days, k = [], i
            while True:
                cur_days.append(ORDER[k])
                if k == j:
                    break
                k = (k + 1) % 7
            rest = dm.group(3)
        else:
            rest = line
        if re.search(r'suljettu|kiinni', rest, re.I):
            cur_days = []
            continue
        m = re.search(r'(\d{1,2})[.:](\d{2})\s*[-–]\s*(\d{1,2})[.:](\d{2})', rest)
        if m and cur_days:
            o, c = int(m.group(1)) * 60 + int(m.group(2)), int(m.group(3)) * 60 + int(m.group(4))
            c = c or 24 * 60
            if 0 <= o <= 24 * 60 and 0 <= c <= 24 * 60 and o != c:
                for d in cur_days:
                    table.setdefault(d, []).append((o, c))
    if not table:
        return ''
    groups, cur = [], None
    for d in ORDER:
        if d not in table:
            if cur:
                groups.append(cur)
                cur = None
            continue
        h = table[d]
        if cur and cur[1] == h and ORDER.index(d) == ORDER.index(cur[2]) + 1:
            cur = (cur[0], cur[1], d)
        else:
            if cur:
                groups.append(cur)
            cur = (d, h, d)
    if cur:
        groups.append(cur)
    return '; '.join(f'{a if a == b else f"{a}-{b}"} {o // 60:02d}:{o % 60:02d}-{c // 60:02d}:{c % 60:02d}'
                     for a, h, b in groups for o, c in h)


def normalize(u, today):
    loc = (u.get('location') or {}).get('coordinates') or [None, None]
    name = pick(u.get('name'))
    if not name or loc[1] is None:
        return None
    services = [s for s in (u.get('services') or []) if s in SERVICES]
    tags = dict(SERVICES[min(services, key=list(SERVICES).index)]) if services else {}
    tags['name'] = name
    hours = ''
    for c in u.get('connections') or []:
        if c.get('section_type') == 'OPENING_HOURS':
            hours = parse_fi_hours(pick(c.get('name')))
            if hours:
                break
    phone = u.get('phone') if isinstance(u.get('phone'), str) else None
    return row(ref=f"servicemap:{u['id']}", source='servicemap', name=name, lat=float(loc[1]), lon=float(loc[0]),
               precision='aggregator', postcode=(u.get('address_zip') or '').strip() or None,
               city=(u.get('municipality') or '').title() or None, address=pick(u.get('street_address')) or None,
               phone=phone or None, website=pick(u.get('www')) or None, opening_hours=hours or None, source_date=today,
               tags=tags, extra={k: v for k, v in dict(data_source=u.get('data_source'), provider_type=u.get('provider_type'),
                                                       services=services, last_modified=u.get('last_modified_time')).items() if v})


def units(municipality, get=None):
    """Every unit of the food services in one municipality, once each."""
    get = get or (lambda url: json.loads(http_get(url)))
    out = {}
    for sid in SERVICES:
        url = f'{BASE}/unit/?service={sid}&municipality={municipality}&page_size=1000&format=json'
        while url:
            d = get(url)
            for u in d.get('results') or []:
                out.setdefault(u['id'], u)
            url = d.get('next')
            time.sleep(PAUSE)
    return list(out.values())


def fetch(region, cache, out):
    towns = MUNICIPALITIES.get(region['id']) if region.get('country') == 'FI' else None
    if not towns:
        return dict(source='servicemap', rows=0, note='Helsinki capital region only')
    actions_only()
    today = time.strftime('%Y-%m-%d')
    box = grow(region['bbox'], region['halo_m'])
    raw = [u for t in towns for u in units(t)]
    rows = [r for r in (normalize(u, today) for u in raw) if r and inside(box, r['lat'], r['lon'])]
    write_rows(rows, Path(out) / 'servicemap.parquet')
    sources = {}
    for r in rows:
        k = r['extra'].get('data_source') or 'none'
        sources[k] = sources.get(k, 0) + 1
    return dict(source='servicemap', licence=LICENCE, rows=len(rows), units=len(raw), municipalities=list(towns),
                data_sources=sources, with_hours=sum(1 for r in rows if r['opening_hours']), date=today)
