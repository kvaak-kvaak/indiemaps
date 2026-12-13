"""Helsinki's Service Map: the food register's role, with exact positions (D23)."""
import datetime

from builder import assemble, evidence
from builder.common import row
from builder.sources import servicemap as SM

from tests.test_assemble import AS_OF, REGION, rows

# The API's shape (api.hel.fi/servicemap/v2/unit/, read 13 Dec 2026), trimmed.
UNIT = {'id': 81137, 'name': {'fi': 'Bondō', 'sv': 'Bondō', 'en': 'Bondō'},
        'street_address': {'fi': 'Vaasankatu 18', 'sv': 'Vasagatan 18', 'en': 'Vaasankatu 18'}, 'address_zip': '00500',
        'municipality': 'helsinki', 'location': {'type': 'Point', 'coordinates': [24.954487, 60.188255]},
        'www': {'fi': 'https://bondo.fi/'}, 'phone': None, 'provider_type': 'UNKNOWN_PRODUCTION_METHOD',
        'data_source': 'www.myhelsinki.fi', 'last_modified_time': '2026-12-12T07:32:32+02:00', 'services': [869, 577],
        'connections': [{'section_type': 'OPENING_HOURS', 'name': {'fi': 'ma-pe 11.00-22.00\nla 12.00-2.00\nsu suljettu'}}]}


def test_finnish_hours():
    assert SM.parse_fi_hours('ma-pe 11.00-22.00\nla 12.00-2.00\nsu suljettu') == 'Mo-Fr 11:00-22:00; Sa 12:00-02:00'
    assert SM.parse_fi_hours('ti-to\n  10.30-14.30\n  16.30-21.30') == 'Tu-Th 10:30-14:30; Tu-Th 16:30-21:30'
    assert SM.parse_fi_hours('ma-su 8.00-0.00') == 'Mo-Su 08:00-24:00'
    assert SM.parse_fi_hours('Aikajakso 24.12.2026-26.12.2026 suljettu') == ''
    assert SM.parse_fi_hours('Avoinna tilauksesta') == ''


def test_a_unit_becomes_a_row():
    r = SM.normalize(UNIT, '2026-12-13')
    assert r['ref'] == 'servicemap:81137' and r['name'] == 'Bondō' and r['source'] == 'servicemap'
    assert (r['lat'], r['lon']) == (60.188255, 24.954487) and r['address'] == 'Vaasankatu 18' and r['postcode'] == '00500'
    assert r['tags']['amenity'] == 'restaurant'   # restaurant before bar
    assert r['website'] == 'https://bondo.fi/' and r['opening_hours'] == 'Mo-Fr 11:00-22:00; Sa 12:00-02:00'
    assert r['extra']['data_source'] == 'www.myhelsinki.fi'
    assert SM.normalize(dict(UNIT, location=None), '2026-12-13') is None


def test_units_follow_pages_and_keep_each_unit_once(monkeypatch):
    monkeypatch.setattr(SM, 'PAUSE', 0)
    pages = {}
    for sid in SM.SERVICES:
        first = f'{SM.BASE}/unit/?service={sid}&municipality=helsinki&page_size=1000&format=json'
        pages[first] = dict(results=[dict(UNIT)], next=first + '&page=2' if sid == 577 else None)
        pages[first + '&page=2'] = dict(results=[dict(UNIT, id=2)], next=None)
    got = SM.units('helsinki', get=pages.__getitem__)
    assert sorted(u['id'] for u in got) == [2, 81137]


def sm_row(ref, name, lat, lon, **tags):
    return row(ref=ref, source='servicemap', name=name, lat=lat, lon=lon, precision='aggregator', source_date='2026-12-13',
               tags=dict(tags, name=name), extra={'data_source': 'www.myhelsinki.fi'})


def test_the_service_map_confirms_places_and_never_makes_one():
    r = rows()
    r['servicemap'] = [sm_row('servicemap:1', 'Papitos', 51.54, 0.7101, amenity='restaurant'),
                       sm_row('servicemap:2', 'Probably Gone Ltd', 51.53, 0.7501, amenity='restaurant'),
                       sm_row('servicemap:3', 'Nowhere Else', 51.58, 0.84, amenity='cafe')]
    places, audit, stats, _ = assemble.build(REGION, r, AS_OF, 0.77)
    places = {p['id']: p for p in places}
    assert 'servicemap:1' in places['osm:n1']['refs']
    # A low-confidence Overture listing on the spot, confirmed: Overture's row is the place.
    assert 'servicemap:2' in places['ovt:b']['refs']
    assert 'servicemap:3' not in str(list(places)) and any(a.get('reason') == 'servicemap_unmatched' for a in audit)
    assert stats['servicemap']['linked'] == 1 and stats['servicemap']['corroborated_overture'] == 1
    assert stats['servicemap']['unmatched'] == 1


def test_listed_by_the_city_weighs_like_a_recent_inspection():
    e = evidence.item(sm_row('servicemap:1', 'X', 60.1, 24.9), datetime.date(2026, 12, 13))
    assert e['kind'] == 'listed_by_city' and e['weight'] == 0.6
