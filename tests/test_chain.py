"""Chains' own branch lists (Finland: Fresh's October harvest), read like AllThePlaces."""
import datetime

from builder import assemble, evidence
from builder.common import row
from builder.sources import chain

from tests.test_assemble import AS_OF, REGION, rows


def test_week_hours_collapse_and_closed_days_drop():
    days = ['10:30 - 21:00'] * 5 + ['Suljettu', '12:00-18:00']
    assert chain.week(days) == 'Mo-Fr 10:30-21:00; Su 12:00-18:00'
    assert chain.week(['15:00-01:30'] * 4 + ['15:00-03:30'] * 2 + ['15:00-01:30']) == \
        'Mo-Th 15:00-01:30; Fr,Sa 15:00-03:30; Su 15:00-01:30'
    assert chain.week(['06:30:00-22:00:00'] * 7) == 'Mo-Su 06:30-22:00'
    assert chain.week(['by appointment'] + ['09-17'] * 6) is None
    assert chain.week(['Suljettu'] * 7) is None


def test_addresses_in_the_lists_forms():
    a = chain.address_parts
    assert a('Tikkurilantie 46, 01300, Vantaa') == ('Tikkurilantie 46', '01300', 'Vantaa')
    assert a('Kantelettarentie 1 (2. krs) 00420 Helsinki <br />Ma-Pe 8-21') == ('Kantelettarentie 1', '00420', 'Helsinki')
    assert a({'@type': 'PostalAddress', 'streetAddress': 'Alajärventie 14', 'postalCode': '62900',
              'addressLocality': 'ALAJÄRVI'}) == ('Alajärventie 14', '62900', 'Alajärvi')
    assert a('Veturitie 11&#44; A-4054  Helsinki&#44;  Uusimaa 00520') == ('Veturitie 11', '00520', 'Helsinki')
    assert a('Asematunneli  Helsinki,  Uusimaa 00100') == ('Asematunneli', '00100', 'Helsinki')


def s_record(name, category, kind='venue', osm_tags=None, needs_review=False, rule='x', url='', services=()):
    return dict(id='s_etukortti:' + name, name=name, lat=60.17, lng=24.94, address='Mannerheimintie 1', postcode='00100',
                city='Helsinki', phone='', url=url, category=category, services=list(services),
                classification=dict(record_kind=kind, osm_tags=osm_tags or {}, needs_review=needs_review, rule=rule))


def test_s_etukortti_keeps_venues_and_holds_unsure_ones():
    recs = [s_record('Alepa Kamppi', 'convenience_store', osm_tags={'shop': 'convenience'}),
            s_record('ABC-lataus Kamppi', 'ev_charging', kind='service'),
            s_record('Sailor\'s', 'food_drink_unspecified', needs_review=True, url='https://www.raflaamo.fi/fi/ravintola/helsinki/sailors'),
            s_record('Mystery', 'unclassified', needs_review=True),
            s_record('ABC Pihlajisto Helsinki', 'service_station', needs_review=True, rule='abc_station_provider',
                     services=[{'serviceType': {'name': '95 E10'}}]),
            s_record('Radisson Blu kokous- ja juhlatilat', 'restaurant')]
    out = {r['name']: r for r in chain.s_etukortti(recs, '2026-10-13', {'https://www.raflaamo.fi/fi/ravintola/helsinki/sailors'})}
    assert set(out) == {'Alepa Kamppi', 'Sailor\'s', 'Mystery', 'ABC Pihlajisto Helsinki'}
    assert out['Alepa Kamppi']['brand'] == 'Alepa' and not out['Alepa Kamppi']['extra'].get('match_only')
    assert out['Sailor\'s']['tags']['amenity'] == 'restaurant' and not out['Sailor\'s']['extra'].get('match_only')
    assert out['Mystery']['extra']['match_only']
    assert out['ABC Pihlajisto Helsinki']['tags']['amenity'] == 'fuel' and out['ABC Pihlajisto Helsinki']['brand'] == 'ABC'
    assert not out['ABC Pihlajisto Helsinki']['extra'].get('match_only')


def chain_row(ref, name, lat, lon, date='2026-10-13', match_only=False, **tags):
    return row(ref=ref, source='chain', name=name, brand=tags.get('brand'), lat=lat, lon=lon, precision='brand',
               source_date=date, tags=dict(tags, name=name), extra=dict(list='s_etukortti', match_only=match_only or None))


def test_chain_rows_link_make_places_and_hold_unsure_ones():
    r = rows()
    r['chain'] = [chain_row('chain:s/1', 'Tesco Express', 51.55, 0.72 + 0.0001, shop='convenience', brand='Tesco'),
                  chain_row('chain:s/2', 'Fazer Cafe Kamppi', 51.56, 0.66, amenity='cafe', brand='Fazer Cafe'),
                  chain_row('chain:s/3', 'Who Knows', 51.57, 0.67, match_only=True)]
    places, audit, stats, _ = assemble.build(REGION, r, AS_OF, 0.77)
    places = {p['id']: p for p in places}
    assert 'chain:s/1' in places['osm:n3']['refs']
    assert places['chain:s/2']['status'] == 'open'
    assert 'chain:s/3' not in places and any(a.get('reason') == 'chain_match_only_unmatched' for a in audit)
    assert stats['chain']['linked'] == 1 and stats['chain']['new_places'] == 1 and stats['chain']['held'] == 1


def test_a_chain_list_stops_pinning_alone_after_six_months():
    def weight(date):
        return evidence.item(chain_row('chain:s/1', 'X', 51.5, 0.7, date=date), datetime.date(2026, 12, 13))['weight']
    assert weight('2026-11-20') == 0.9
    assert weight('2026-10-13') == 0.6
    assert weight('2026-05-01') == 0.45
