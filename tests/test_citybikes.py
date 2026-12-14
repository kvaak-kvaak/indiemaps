"""City-bike stations are searchable, never map pins (D26)."""
from builder import assemble
from builder import categories as C
from builder.crawl.run import targets
from builder.sources import osm as O

from tests.test_assemble import AS_OF, REGION, osm, rows


def feature(**tags):
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [24.95, 60.17]},
            'properties': {'@type': 'node', '@id': 5, '@timestamp': 1765000000, **tags}}


def test_a_station_is_searchable_a_rental_shop_is_a_business():
    station = {'amenity': 'bicycle_rental', 'bicycle_rental': 'docking_station', 'network': 'Helsinki City Bikes'}
    assert C.is_venue(station) and C.search_only(station)
    assert not C.search_only({'amenity': 'bicycle_rental', 'bicycle_rental': 'shop'})
    assert not C.search_only({'amenity': 'bicycle_rental', 'shop': 'bicycle'})
    assert O.normalize(feature(**station))['name'] == 'Helsinki City Bikes'
    assert O.normalize(feature(amenity='bicycle_rental'))['name'] == 'City bikes'
    assert O.normalize(feature(amenity='bicycle_rental', name='Kaivopuisto'))['name'] == 'Kaivopuisto'


def test_a_fresh_station_stays_search_only_and_is_not_crawled():
    r = rows()
    r['osm'] += [osm('osm:n70', 'Kaivopuisto', 51.53, 0.70, amenity='bicycle_rental', network='City Bikes',
                     website='https://www.hsl.fi/citybikes'),
                 osm('osm:n71', 'Rent A Bike', 51.531, 0.70, amenity='bicycle_rental', bicycle_rental='shop')]
    r['osm'] = [dict(x, source_date='2026-11-30') if x['ref'] in ('osm:n70', 'osm:n71') else x for x in r['osm']]
    places, _, _, _ = assemble.build(REGION, r, AS_OF, 0.77)
    by = {p['id']: p for p in places}
    assert by['osm:n70']['status'] == 'unknown' and by['osm:n70']['search_only'] == 'city_bikes'
    assert by['osm:n71']['status'] == 'open'
    assert not any('osm:n70' in t['place_ids'] for t in targets(places).values())


def test_a_station_named_after_a_place_beside_it_stays_apart():
    r = rows()
    r['osm'] += [osm('osm:n72', 'Papitos', 51.54 + 0.0001, 0.71, amenity='bicycle_rental', bicycle_rental='docking_station')]
    places, _, _, _ = assemble.build(REGION, r, AS_OF, 0.77)
    by = {p['id']: p for p in places}
    assert 'osm:n72' in by and by['osm:n72']['refs'] == ['osm:n72']
    assert 'osm:n72' not in by['osm:n1']['refs']
