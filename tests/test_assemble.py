import datetime

from builder import assemble, specimens
from builder.common import row

REGION = {'id': 'test', 'bbox': [51.50, 0.60, 51.60, 0.85], 'locality_words': ['southend']}
AS_OF = datetime.date(2026, 12, 5)
NEAR = 0.0002   # about 22 m of latitude


def osm(ref, name, lat, lon, **tags):
    extra = {'fhrs_id': tags.pop('fhrs_id')} if 'fhrs_id' in tags else {}
    return row(ref=ref, source='osm', name=name, lat=lat, lon=lon, precision='survey' if ref.startswith('osm:n') else 'building',
               brand=tags.get('brand'), source_date='2026-06-01', tags=dict(tags, name=name), extra=extra)


def rows():
    filler = [osm(f'osm:n9{i}', f'Shop {w}', 51.52 + i * 0.0005, 0.65, shop='yes')
              for i, w in enumerate('alpha beta gamma delta epsilon zeta eta theta iota kappa'.split())]
    return {
        'osm': filler + [
            osm('osm:n1', 'Papitos', 51.54, 0.71, amenity='restaurant', fhrs_id='1'),
            osm('osm:w2', 'Papitos', 51.54 + NEAR, 0.71, amenity='restaurant'),
            osm('osm:n3', 'Tesco Express', 51.55, 0.72, shop='convenience', brand='Tesco'),
        ],
        'atp': [row(ref='atp:tesco_gb/9', source='atp', name='Tesco Express', brand='Tesco', lat=51.55 + NEAR / 2, lon=0.72,
                    precision='brand', source_date='2026-11-30', opening_hours='Mo-Su 06:00-23:00', tags={'shop': 'convenience'},
                    extra={'spider': 'tesco_gb'})],
        'overture': [
            row(ref='ovt:a', source='overture', name='Moonfish Cafe', lat=51.53, lon=0.70, precision='aggregator',
                source_date='2026-11-19', tags={'amenity': 'cafe'}, extra={'confidence': 0.92, 'category': 'cafe'}),
            row(ref='ovt:b', source='overture', name='Probably Gone Ltd', lat=51.53, lon=0.75, precision='aggregator',
                source_date='2026-11-19', tags={}, extra={'confidence': 0.4}),
        ],
        'fsa': [
            row(ref='fsa:1', source='fsa', name='Papitos', lat=51.5409, lon=0.711, precision='postcode',
                source_date='2025-05-01', extra={'in_scope': True}),
            row(ref='fsa:2', source='fsa', name='Zanzibar Grill', lat=51.51, lon=0.80, precision='postcode',
                source_date='2025-05-01', extra={'in_scope': True}),
        ],
    }


def built():
    r = rows()
    places, audit, stats, namer = assemble.build(REGION, r, AS_OF, 0.77)
    return r, {p['id']: p for p in places}, audit, stats, namer


def test_osm_node_and_way_of_one_venue_merge_and_the_node_pins():
    _, places, _, stats, _ = built()
    p = places['osm:n1']
    assert 'osm:w2' in p['refs'] and 'osm:w2' not in places
    assert p['position']['ref'] == 'osm:n1' and stats['osm']['duplicates_merged'] == 1


def test_atp_attaches_and_fills_hours_without_moving_the_pin():
    _, places, *_ = built()
    p = places['osm:n3']
    assert 'atp:tesco_gb/9' in p['refs'] and p['position']['source'] == 'osm'
    assert p['fields']['opening_hours'] == {'value': 'Mo-Su 06:00-23:00', 'source': 'atp', 'ref': 'atp:tesco_gb/9'}
    assert p['status'] == 'open'


def test_overture_gate_and_fsa_evidence_only():
    _, places, audit, stats, _ = built()
    assert 'ovt:a' in places and 'ovt:b' not in places
    reasons = {a['ref']: a['reason'] for a in audit}
    assert reasons['ovt:b'] == 'overture_unmatched_below_gate' and reasons['fsa:2'] == 'fsa_unmatched'
    assert 'fsa:1' in places['osm:n1']['refs'] and stats['fsa']['linked_by_fhrs_id'] == 1
    assert all(not p['id'].startswith('fsa:') and p['position']['source'] != 'fsa' for p in places.values())


def test_answer_key_scores_the_matcher_alone():
    r, places, _, _, namer = built()
    key = assemble.answer_key(namer, r, list(places.values()))
    assert key['pairs'] == 1 and key['found'] == 1 and key['wrong'] == 0


def test_specimen_checks():
    _, places, *_ = built()
    ps = list(places.values())
    assert specimens.check({'separate': [{'name': 'papitos'}, {'name': 'tesco'}]}, ps)[0] == 'pass'
    assert specimens.check({'linked': [{'ref': 'fsa:1'}, {'ref': 'osm:w2'}]}, ps)[0] == 'pass'
    assert specimens.check({'distinct': {'name': 'papitos', 'source': 'osm'}}, ps)[0] == 'fail'
    assert specimens.check({'pin_source': {'select': {'name': 'moonfish'}, 'source': 'osm'}}, ps)[0] == 'fail'
    assert specimens.check({'single': {'name': 'nobody here'}}, ps)[0] == 'not_found'
    assert specimens.check({'pending': 'later'}, ps)[0] == 'pending'


def test_specimens_file_parses():
    cases = specimens.load('southend')
    assert len(cases) >= 10 and all('id' in c and 'why' in c for c in cases)


def test_hand_decisions_apply_only_while_both_refs_exist():
    decisions = [{'link': ['osm:n3', 'fsa:2'], 'why': 'test'}, {'link': ['osm:n404', 'fsa:1'], 'why': 'gone'}]
    places, audit, stats, _ = assemble.build(REGION, rows(), AS_OF, 0.77, decisions)
    by_id = {p['id']: p for p in places}
    assert 'fsa:2' in by_id['osm:n3']['refs'] and 'fsa:2' not in {a['ref'] for a in audit}
    assert stats['decisions']['applied'] == 1 and stats['decisions']['not_applied'] == 1


def ovt(ref, name, lat, lon, conf, category):
    """An Overture row; the build derives its tags from the category."""
    return row(ref=ref, source='overture', name=name, lat=lat, lon=lon, precision='aggregator',
               source_date='2026-11-19', tags={'name': name}, extra={'confidence': conf, 'category': category})


def test_low_confidence_listing_confirmed_by_a_registration_becomes_a_place():
    r = rows()
    r['overture'].append(ovt('ovt:z', 'Zanzibar Grill', 51.5101, 0.8001, 0.5, 'restaurant'))
    places, audit, stats, _ = assemble.build(REGION, r, AS_OF, 0.77)
    p = next(p for p in places if p['id'] == 'ovt:z')
    assert 'fsa:2' in p['refs'] and p['position']['source'] == 'overture'
    assert not {'ovt:z', 'fsa:2'} & {a['ref'] for a in audit} and stats['fsa']['corroborated_overture'] == 1


def test_duplicate_listings_attach_instead_of_making_places():
    r = rows()
    r['overture'] += [ovt('ovt:a2', 'Moonfish Cafe', 51.5301, 0.70, 0.9, 'cafe'),
                      ovt('ovt:t2', 'Tesco Express', 51.5501, 0.72, 0.95, 'convenience_store')]
    places, _, stats, _ = assemble.build(REGION, r, AS_OF, 0.77)
    ids = {p['id'] for p in places}
    assert len([i for i in ids if i in ('ovt:a', 'ovt:a2')]) == 1
    assert 'ovt:t2' not in ids and stats['overture']['duplicates_attached'] >= 1


def test_overture_only_needs_a_venue_category():
    r = rows()
    r['overture'].append(ovt('ovt:pro', 'Smith Consulting', 51.56, 0.70, 0.99, 'professional_service'))
    places, audit, *_ = assemble.build(REGION, r, AS_OF, 0.77)
    assert 'ovt:pro' not in {p['id'] for p in places}
    assert {'ref': 'ovt:pro', 'reason': 'overture_only_not_a_venue_category'}.items() <= next(a for a in audit if a['ref'] == 'ovt:pro').items()


def test_delisted_registration_keeps_an_osm_place_from_open():
    r = rows()
    r['osm'].append(osm('osm:n77', 'Nagawa', 51.57, 0.66, amenity='restaurant', fhrs_id='1426811'))
    places, *_ = assemble.build(REGION, r, AS_OF, 0.77)
    p = next(p for p in places if p['id'] == 'osm:n77')
    assert p['status'] == 'unknown' and any(e['kind'] == 'register_delisted' for e in p['evidence'])


def test_user_confirmed_places_show_and_hidden_pins_go():
    r = rows()
    r['overture'].append(ovt('ovt:k', 'Khan Super Market', 51.571, 0.661, 0.9, 'convenience_store'))
    r['osm'].append(osm('osm:n77', 'Nagawa', 51.57, 0.66, amenity='restaurant', fhrs_id='1426811'))
    r['osm'].append(osm('osm:n78', 'Costa', 51.58, 0.70, amenity='cafe'))
    decisions = [dict(exists='ovt:k', date='2026-09-27', source='Fresh review/spatial-fhrs'),
                 dict(exists='osm:n77', date='2026-09-27', source='Fresh review/recovery'),
                 dict(hide='osm:n78', source='Fresh review/atp-chains'),
                 dict(exists='osm:n404', source='Fresh review/recovery')]
    places, _, stats, _ = assemble.build(REGION, r, AS_OF, 0.77, decisions)
    by_id = {p['id']: p for p in places}
    assert by_id['ovt:k']['status'] == 'open' and by_id['ovt:k']['decided_by']['source'] == 'user'
    assert by_id['osm:n77']['status'] == 'open'  # the user's confirmation outweighs a delisted registration
    assert by_id['osm:n78']['status'] == 'hidden'
    assert stats['decisions']['confirmed'] == 2 and stats['decisions']['hidden'] == 1 and stats['decisions']['not_applied'] == 1


def test_fresh_overture_contributor_policy():
    r = rows()
    extra = [('ovt:fsq', 'Bloom Florist', ['Foursquare', 'Overture'], 0.77),
             ('ovt:ms', 'Hair By Kim', ['Microsoft', 'Overture'], 0.95),
             ('ovt:evri', 'Evri ParcelShop', ['Microsoft', 'Overture'], 0.95),
             ('ovt:meta', 'Gull Bakery', ['meta', 'Overture'], 0.995),
             ('ovt:bq', 'Gull Accounts Bakery', ['BrightQuery', 'Overture'], 0.999)]
    for i, (ref, name, ds, conf) in enumerate(extra):
        o = ovt(ref, name, 51.58 + i * 0.003, 0.80, conf, 'bakery')
        o['extra']['datasets'] = ds
        r['overture'].append(o)
    places, audit, stats, _ = assemble.build(dict(REGION, country='GB'), r, AS_OF, 0.77)
    by_id = {p['id']: p for p in places}
    reasons = {a['ref']: a['reason'] for a in audit}
    assert reasons['ovt:fsq'] == 'overture_foursquare' and reasons['ovt:ms'] == 'overture_microsoft_uk'
    assert 'ovt:evri' in by_id
    assert by_id['ovt:meta']['status'] == 'open' and by_id['ovt:meta']['evidence'][0]['kind'] == 'listed_exceptional'
    assert by_id['ovt:bq']['status'] == 'unknown'  # BrightQuery isn't Meta: high confidence alone doesn't pin it
    assert stats['overture']['contributors_dropped'] == {'overture_foursquare': 1, 'overture_microsoft_uk': 1}


def test_osm_alone_pins_only_when_touched_in_six_months():
    r = rows()
    r['osm'] += [osm('osm:n61', 'Fresh Paint Gallery', 51.59, 0.80, shop='art'),
                 osm('osm:n62', 'Old Paint Gallery', 51.595, 0.81, shop='art')]
    r['osm'][-2]['source_date'] = '2026-10-01'
    r['osm'][-1]['source_date'] = '2025-09-01'
    places, *_ = assemble.build(REGION, r, AS_OF, 0.77)
    by_id = {p['id']: p for p in places}
    assert by_id['osm:n61']['status'] == 'open' and by_id['osm:n62']['status'] == 'unknown'


def test_brightquery_confidence_is_ignored():
    from builder import evidence
    m = dict(source='overture', ref='ovt:b', source_date='2026-11-19', extra={'datasets': ['BrightQuery', 'Overture']})
    for conf in (0.5, 0.999):
        m['extra']['confidence'] = conf
        assert evidence.item(m, AS_OF)['weight'] == evidence.BRIGHTQUERY_WEIGHT


def ch(num, name, address, pc):
    from builder.common import addr_key, postcode
    return row(ref=f'ch:{num}', source='ch', name=name, precision='postcode', postcode=pc, address=address,
               source_date='2026-12-01', extra={'postcode_key': postcode(pc), 'premises': addr_key(*address.split(','))})


def test_an_active_company_at_the_premises_pins_a_place():
    r = rows()
    ovt_row = lambda ref, name, addr, ds: row(
        ref=ref, source='overture', name=name, lat=51.57, lon=0.70 + len(r['overture']) * 0.01, precision='aggregator',
        source_date='2026-11-19', postcode='SS9 1DJ', address=addr, tags={'shop': 'beauty'},
        extra={'confidence': 0.7, 'category': 'beauty_salon', 'datasets': [ds]})
    r['overture'] += [ovt_row('ovt:m1', 'Pinky Nails Southend', '506 London Rd', 'meta')]
    r['overture'] += [ovt_row('ovt:m2', 'Icon Beauty', '12 London Rd', 'meta')]
    r['overture'] += [ovt_row('ovt:b1', 'Just Fox', '57a London Road', 'BrightQuery')]
    r['ch'] = [ch('1', 'PINKY NAILS LTD', '506 LONDON ROAD, WESTCLIFF-ON-SEA', 'SS9 1DJ'),
               ch('2', 'ICON BEAUTY LIMITED', '99 LONDON ROAD, LEIGH-ON-SEA', 'SS9 1DJ'),   # registered elsewhere
               ch('3', 'JUST FOX LIMITED', '57A LONDON ROAD, LEIGH ON SEA', 'SS9 1DJ')]
    places, _, stats, _ = assemble.build(REGION, r, AS_OF, 0.5)
    by = {p['id']: p for p in places}
    assert by['ovt:m1']['status'] == 'open' and any(e['kind'] == 'company_premises' for e in by['ovt:m1']['evidence'])
    assert by['ovt:m2']['status'] == 'unknown'
    assert by['ovt:b1']['status'] == 'unknown' and stats['ch']['brightquery_only'] == 1


def test_area_boundary_decides_membership(tmp_path):
    import json
    from builder.common import area_test
    sq = [[0.70, 51.53], [0.75, 51.53], [0.75, 51.56], [0.70, 51.56], [0.70, 51.53]]
    (tmp_path / 'a.geojson').write_text(json.dumps(dict(type='Feature', properties={}, geometry=dict(type='Polygon', coordinates=[sq]))))
    test = area_test(dict(REGION, area='a.geojson'), tmp_path)
    assert test(51.54, 0.72) and not test(51.54, 0.80) and not test(51.52, 0.72)
    assert area_test(REGION)(51.54, 0.80)   # no boundary: the box


def test_osm_node_twins_merge_unless_something_tells_them_apart():
    from builder.assemble import osm_duplicates
    from builder.match import Namer

    def node(ref, lat, **tags):
        return dict(ref=ref, source='osm', name='Gymkhana', lat=lat, lon=-0.14, tags={'amenity': 'restaurant', **tags},
                    extra={})
    full = node('osm:n4546702589', 51.5100, **{'addr:housenumber': '42', 'phone': '+44 20 3011 5900'})
    bare = node('osm:n5943494585', 51.50995)                                   # 5.6 m south, no address
    rows = [full, bare]
    assert osm_duplicates(Namer(rows), rows) == {'osm:n5943494585': 'osm:n4546702589'}
    shop58 = dict(full, ref='osm:n7549942990', name='Oliver Spencer', tags={'shop': 'clothes', 'addr:housenumber': '58'})
    shop62 = dict(bare, ref='osm:n9549942992', name='Oliver Spencer', tags={'shop': 'clothes', 'addr:housenumber': '62'})
    rows = [shop58, shop62]
    assert osm_duplicates(Namer(rows), rows) == {}


def test_osm_mapping_alone_pins_a_station():
    import datetime
    from builder import evidence
    old = dict(source='osm', ref='osm:n6733461093', extra={}, source_date='2019-05-01',
               tags={'railway': 'station', 'public_transport': 'station', 'name': 'Southend Central'})
    assert evidence.item(old, datetime.date(2026, 12, 8))['weight'] == 0.6
    shop = dict(old, tags={'shop': 'bakery'})
    assert evidence.item(shop, datetime.date(2026, 12, 8))['weight'] == 0.35
