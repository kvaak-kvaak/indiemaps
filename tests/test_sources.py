import pytest
import io
import json
import zipfile

from builder.sources import atp, fsa, osm, overture


def osm_feature(geom, **props):
    return {'type': 'Feature', 'geometry': geom, 'properties': props}


def test_osm_node_is_a_surveyed_place():
    r = osm.normalize(osm_feature({'type': 'Point', 'coordinates': [0.71, 51.54]}, **{
        '@type': 'node', '@id': 123, '@timestamp': 1700000000, '@version': 3, 'amenity': 'cafe', 'name': 'Cafe X',
        'addr:housenumber': '12', 'addr:street': 'High Street', 'fhrs:id': '555'}))
    assert r['ref'] == 'osm:n123' and r['precision'] == 'survey'
    assert r['address'] == '12 High Street' and r['extra']['fhrs_id'] == '555'
    assert r['source_date'] == '2023-11-14' and r['tags']['amenity'] == 'cafe'


def test_osm_building_pin_is_inside_the_outline():
    ring = [[0.70, 51.50], [0.72, 51.50], [0.72, 51.52], [0.70, 51.52], [0.70, 51.50]]
    r = osm.normalize(osm_feature({'type': 'Polygon', 'coordinates': [ring]},
                                  **{'@type': 'way', '@id': 9, 'shop': 'bakery', 'name': 'Buns'}))
    assert r['ref'] == 'osm:w9' and r['precision'] == 'building'
    assert 0.70 < r['lon'] < 0.72 and 51.50 < r['lat'] < 51.52


def test_osm_skips_street_furniture_and_keeps_closures():
    pt = {'type': 'Point', 'coordinates': [0.7, 51.5]}
    assert osm.normalize(osm_feature(pt, **{'@type': 'node', '@id': 1, 'amenity': 'bench', 'name': 'Bench'})) is None
    assert osm.normalize(osm_feature(pt, **{'@type': 'node', '@id': 2, 'amenity': 'cafe'})) is None
    closed = osm.normalize(osm_feature(pt, **{'@type': 'node', '@id': 3, 'disused:shop': 'bakery', 'name': 'Old Buns'}))
    assert closed['extra']['lifecycle'] == 'disused:shop=bakery'


def test_atp_feature_lines():
    assert atp.feature_props(b'{"type":"Feature","properties":{"ref":"1"}},\n') == {'ref': '1'}
    assert atp.feature_props(b'{"type":"Feature","properties":{"ref":"2"}}]}\n') == {'ref': '2'}
    assert atp.feature_props(b'garbage\n') is None


def test_atp_zip_keeps_brands_in_country():
    head = b'{"type":"FeatureCollection","dataset_attributes":{"@spider":"tesco_gb","spider:collection_time":"2026-11-30T01:02:03","lineage":"S_ATP_BRANDS"},"features":[\n'
    gb = {'type': 'Feature', 'properties': {'ref': '7', 'name': 'Tesco Express', 'brand': 'Tesco', 'shop': 'convenience',
                                            'addr:country': 'GB', '@spider': 'tesco_gb'},
          'geometry': {'type': 'Point', 'coordinates': [0.71, 51.54]}}
    fr = dict(gb, properties=dict(gb['properties'], ref='8'), geometry={'type': 'Point', 'coordinates': [2.35, 48.85]})
    body = head + json.dumps(gb).encode() + b',\n' + json.dumps(fr).encode() + b'\n]}\n'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('output/tesco_gb.geojson', body)
    rows, ledger = atp.read_zip(io.BytesIO(buf.getvalue()), 'GB')['GB']
    assert [r['ref'] for r in rows] == ['atp:tesco_gb/7']
    assert rows[0]['source_date'] == '2026-11-30' and rows[0]['tags']['shop'] == 'convenience'
    assert ledger['tesco_gb']['in_country'] == 1 and ledger['tesco_gb']['features'] == 2


def test_fsa_both_collection_shapes():
    e = {'FHRSID': 42, 'BusinessName': 'Papitos', 'BusinessType': 'Restaurant/Cafe/Canteen', 'AddressLine1': '1 High St',
         'AddressLine4': 'Southend-on-sea', 'PostCode': 'SS1 1AA', 'RatingValue': '5', 'RatingDate': '2025-03-01T00:00:00',
         'Geocode': {'Longitude': '0.71', 'Latitude': '51.54'}, 'LocalAuthorityName': 'Southend-On-Sea'}
    for coll in ([e], {'EstablishmentDetail': [e]}):
        items = fsa.establishments({'FHRSEstablishment': {'EstablishmentCollection': coll}})
        r = fsa.normalize(items[0])
        assert r['ref'] == 'fsa:42' and r['precision'] == 'postcode' and r['lat'] == 51.54
        assert r['extra']['in_scope'] and r['tags'] == {'amenity': 'restaurant'} and r['source_date'] == '2025-03-01'
    mobile = fsa.normalize(dict(e, BusinessType='Mobile caterer', Geocode=None))
    assert mobile['extra']['in_scope'] is False and mobile['lat'] is None


def test_overture_maps_category_to_osm_tags():
    r = overture.normalize({'id': 'abc', 'name': 'Sushi Go', 'category': 'japanese_restaurant', 'confidence': 0.91,
                            'lat': 51.54, 'lon': 0.71, 'datasets': ['meta'], 'phone': '+441702000000'}, '2026-11-19.0')
    assert r['ref'] == 'ovt:abc' and r['tags']['amenity'] == 'restaurant' and r['tags']['cuisine'] == 'japanese'
    assert r['extra']['confidence'] == 0.91 and r['source_date'] == '2026-11-19'


def test_osm_fetch_falls_back_to_the_last_good_extract(tmp_path, monkeypatch):
    """The fallback path must not clobber the bounding box (a shadowed variable did once)."""
    calls = []

    def fail(url, path, **kw):
        raise OSError('refused')

    def fake_run(cmd):
        calls.append(cmd)
        if cmd[1] == 'fileinfo':
            return '2026-11-01T21:00:00Z'
        if cmd[1] == 'export':
            open(cmd[cmd.index('-o') + 1], 'w').close()
        else:
            open(cmd[cmd.index('-o') + 1], 'wb').close()
        return ''
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    def overpass_down(box, tmp):
        raise RuntimeError('overpass down')
    monkeypatch.setattr(osm, 'download', fail)
    monkeypatch.setattr(osm, 'from_overpass', overpass_down)
    monkeypatch.setattr(osm, 'run', fake_run)
    monkeypatch.setattr(osm, 'published', lambda ex: '2026-12-06T21:00:00Z')
    (tmp_path / 'cache' / 'osm').mkdir(parents=True)
    (tmp_path / 'cache' / 'osm' / 'x_y.osm.pbf').write_bytes(b'old')
    region = {'bbox': [51.5, 0.6, 51.6, 0.8], 'halo_m': 0, 'geofabrik': ['x/y']}
    snap = osm.fetch(region, tmp_path / 'cache', tmp_path / 'out')
    assert snap['note'] == 'download failed; last good extract used'
    assert 'refused' in snap['extracts'][0]['fallback'] and 'overpass down' in snap['extracts'][0]['fallback']
    extract = next(c for c in calls if c[1] == 'extract')
    assert extract[3] == '0.6,51.5,0.8,51.6'


def test_address_keys_read_number_ranges():
    from builder.common import addr_key
    assert addr_key('376-378 London Road') == addr_key('376 - 378 London Road, Westcliff-On-Sea') == '376 london road'
    assert addr_key('4/9 York Road, Southend On Sea SS1 2BH') == addr_key('4-18 York Road') == '4 york road'
    assert addr_key('12 & 14 High St') == '12 high street'
    assert addr_key('Unit 3, 12a High St') == '12 high street'
    assert addr_key('Unit 3') is None and addr_key('SS1 2BH') is None


def test_street_and_number_either_way_round():
    from builder.common import street_and_number as sn
    assert sn('Nydalsveien 36') == ('nydalsveien', '36')
    assert sn('Rue De Brabant, 130') == ('rue de brabant', '130')
    assert sn('12 High Street') == ('high street', '12')
    assert sn('Myllypurontie 1, 00920 Helsinki') == ('myllypurontie', '1')
    assert sn('10 rue de Rivoli, 75001 Paris') == ('rue de rivoli', '10')
    assert sn('Chaussée de Louvain 45 bte 2') == ('chaussee de louvain', '45')
    assert sn('0484 Oslo') == (None, None) and sn('Brussel-Zuid, Avenue Fonsy') == (None, None)
    assert sn(None) == (None, None) and sn('Unit 3') == (None, None)


def test_address_keys_follow_the_country():
    from builder.common import addr_key, address_country
    try:
        address_country('FI')
        assert addr_key('Myllypurontie 1') == addr_key('1 Myllypurontie') == '1 myllypurontie'
        assert addr_key('Myllypurontie 1, 00920 Helsinki') == '1 myllypurontie'
        assert addr_key('Antti Korpin tie 3') == addr_key('Antti Korpintie 3') == addr_key('3 Antti Korpin tie') == '3 anttikorpintie'
        assert addr_key('Mannerheimintie 12 B 5') == '12 mannerheimintie'
        assert addr_key('Kauppakeskus Jumbo, Vantaanportinkatu 3') == '3 vantaanportinkatu'
        for no in ('00100 Helsinki', 'PL 123', 'Kerros 2'):
            assert addr_key(no) is None, no
        address_country('SE')
        assert addr_key('Sveavägen 44, 113 50 Stockholm') == '44 sveavagen'
        address_country('NO')
        assert addr_key('Karl Johans gate 22, 0159 Oslo') == '22 karljohansgate'
        assert addr_key('Bjørnstjerne Bjørnsons gate 5') == '5 bjørnstjernebjørnsonsgate'
        address_country('BE')
        assert addr_key('Rue Neuve 123, 1000 Bruxelles') == addr_key('Rue Neuve 123 bte 4') == '123 rueneuve'
        address_country('FR')
        assert addr_key('5 Rue de Rivoli, 75001 Paris') == addr_key('5bis rue de Rivoli') == '5 rue de rivoli'
        assert addr_key('75001 Paris') is None
        address_country('IE')
        assert addr_key('1 Grafton Street, Dublin 2') == '1 grafton street'
        # Britain: a name before the number is a unit or a building, and a long number is a house number.
        address_country('GB')
        assert addr_key('Blue 30, Canvey Road') is None
        assert addr_key('Sutherland House, 1759 London Road, Leigh-on-Sea') == '1759 london road'
    finally:
        address_country(None)


def test_addresses_join_in_the_country_order():
    from builder.common import join_address
    assert join_address('1', 'Myllypurontie', 'FI') == 'Myllypurontie 1'
    assert join_address('12', 'High Street', 'GB') == '12 High Street'
    assert join_address('5', 'Rue de Rivoli', 'FR') == '5 Rue de Rivoli'
    assert join_address(None, 'Rue Neuve', 'BE') == 'Rue Neuve' and join_address(None, None, 'FI') is None


def test_osm_mirrors_and_refetch_age():
    import datetime
    assert osm.mirrors('europe/united-kingdom/england/essex') == [
        'https://download.geofabrik.de/europe/united-kingdom/england/essex-latest.osm.pbf']
    now = datetime.datetime(2026, 12, 5, 12, tzinfo=datetime.timezone.utc)
    assert osm.age_hours('2026-12-04T21:00:00Z', now) == 15
    assert osm.age_hours('', now) == float('inf')


def test_overpass_query_and_response_checks():
    q = osm.overpass_query([51.5, 0.6, 51.6, 0.8])
    assert '[out:json]' in q and '[bbox:51.500000,0.600000,51.600000,0.800000]' in q and 'nwr["amenity"];' in q
    assert '"railway"~"^(halt|station)$"' in q and '"historic"~' in q and 'disused' in q and q.endswith('out center meta;')
    ok = b'{"osm3s": {"timestamp_osm_base": "2026-12-06T09:59:58Z"}, "elements": []}'
    assert osm.overpass_doc(ok)[1] == '2026-12-06T09:59:58Z'
    with pytest.raises(RuntimeError, match='timed out'):
        osm.overpass_doc(b'{"osm3s": {"timestamp_osm_base": "x"}, "remark": "runtime error: Query timed out in query", "elements": []}')
    page = (b'<html><head><title>OSM3S Response</title></head><body><p>The data included in this document is from '
            b'www.openstreetmap.org.</p><p><strong style="color:#FF0000">Error</strong>: runtime error: Query run out '
            b'of memory using about 512 MB of RAM.</p></body></html>')
    with pytest.raises(RuntimeError, match='out of memory'):
        osm.overpass_doc(page)


def test_overpass_features_use_centres_for_ways():
    doc = {'elements': [
        {'type': 'node', 'id': 1, 'lat': 51.53, 'lon': 0.70, 'timestamp': '2025-01-02T00:00:00Z', 'version': 3,
         'tags': {'amenity': 'cafe', 'name': 'Moonfish'}},
        {'type': 'way', 'id': 2, 'center': {'lat': 51.54, 'lon': 0.71}, 'timestamp': '2024-05-06T00:00:00Z',
         'version': 1, 'tags': {'shop': 'bakery', 'name': 'Crumbs'}},
        {'type': 'way', 'id': 3, 'tags': {'shop': 'bakery', 'name': 'No centre'}}]}
    feats = list(osm.overpass_features(doc))
    assert [t for t, _ in feats] == ['node', 'way']
    rows = [osm.normalize(f) for _, f in feats]
    assert [r['ref'] for r in rows] == ['osm:n1', 'osm:w2'] and rows[1]['source_date'] == '2024-05-06'


def test_osm_fetch_uses_overpass_when_forced(tmp_path, monkeypatch):
    calls = []

    def fake_overpass(box, tmp):
        f = dict(type='Feature', geometry=dict(type='Point', coordinates=[0.7, 51.55]),
                 properties={'@type': 'way', '@id': 9, '@timestamp': '2025-01-01T00:00:00Z', '@version': 2,
                             'amenity': 'cafe', 'name': 'Moonfish'})
        r = osm.normalize(f)
        r['precision'] = 'building'
        return [r], dict(extract='overpass', url='https://overpass-api.de/api/interpreter',
                         replication='2026-12-06T09:59:58Z', elements=1)

    def fake_run(cmd):
        calls.append(cmd)
        if cmd[1] == 'fileinfo':
            return '2026-12-06T09:59:58Z'
        open(cmd[cmd.index('-o') + 1], 'w').close()
        return ''
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    monkeypatch.setenv('OSM_VIA', 'overpass')
    monkeypatch.setattr(osm, 'from_overpass', fake_overpass)
    monkeypatch.setattr(osm, 'run', fake_run)
    region = {'bbox': [51.5, 0.6, 51.6, 0.8], 'halo_m': 0, 'geofabrik': ['x/y']}
    snap = osm.fetch(region, tmp_path / 'cache', tmp_path / 'out')
    assert snap['note'] == 'Geofabrik unavailable; Overpass used' and snap['date'] == '2026-12-06'
    assert snap['extracts'][0]['extract'] == 'overpass' and 'x/y' in snap['extracts'][0]['replaces']


def test_overture_categories_recognise_venues_not_trades():
    from builder.categories import from_overture, is_venue
    venue = ['british_restaurant', 'african_restaurant', 'seafood_restaurant', 'bar_and_grill_restaurant', 'brewery',
             'food_truck_stand', 'custom_cakes_shop', 'health_food_store', 'christian_place_of_worship',
             'womens_clothing_store', 'gift_shop', 'spa', 'doctors_office', 'music_venue', 'auto_dealer', 'cocktail_bar']
    trade = ['building_supply_store', 'professional_service', 'contractor', 'caterer', 'it_service_and_computer_repair',
             'beauty_product_supplier', 'food_delivery_service', 'advertising_agency', 'parking', 'package_locker',
             'shopping', None]
    assert [c for c in venue if not is_venue(from_overture(c))] == []
    assert [c for c in trade if is_venue(from_overture(c))] == []
    assert from_overture('african_restaurant')['cuisine'] == 'african'
    assert 'cuisine' not in from_overture('bar_and_grill_restaurant')


def test_osm_fallback_prefers_the_newer_saved_overpass_answer(tmp_path, monkeypatch):
    calls = {'n': 0}

    def good(box, tmp):
        f = dict(type='Feature', geometry=dict(type='Point', coordinates=[0.7, 51.55]),
                 properties={'@type': 'node', '@id': 5, '@timestamp': '2025-01-01T00:00:00Z', '@version': 1,
                             'amenity': 'cafe', 'name': 'Moonfish'})
        return [osm.normalize(f)], dict(extract='overpass', url='u', replication='2026-12-06T19:07:50Z', elements=1)

    def down(box, tmp):
        raise RuntimeError('database down')

    def fake_run(cmd):
        if cmd[1] == 'fileinfo':
            return '2026-12-04T21:21:30Z'
        open(cmd[cmd.index('-o') + 1], 'w').close()
        return ''
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    monkeypatch.setenv('OSM_VIA', 'overpass')
    monkeypatch.setattr(osm, 'run', fake_run)
    monkeypatch.setattr(osm, 'published', lambda ex: '2026-12-06T21:00:00Z')
    (tmp_path / 'cache' / 'osm').mkdir(parents=True)
    (tmp_path / 'cache' / 'osm' / 'x_y.osm.pbf').write_bytes(b'old')
    region = {'id': 't', 'bbox': [51.5, 0.6, 51.6, 0.8], 'halo_m': 0, 'geofabrik': ['x/y']}
    monkeypatch.setattr(osm, 'from_overpass', good)
    osm.fetch(region, tmp_path / 'cache', tmp_path / 'out1')
    monkeypatch.setattr(osm, 'from_overpass', down)
    snap = osm.fetch(region, tmp_path / 'cache', tmp_path / 'out2')
    assert snap['note'] == 'download failed; last good Overpass answer used' and snap['rows'] == 1
    assert snap['date'] == '2026-12-06' and 'database down' in snap['extracts'][0]['fallback']


def test_area_jobs_use_the_shared_extracts_and_never_download(tmp_path, monkeypatch):
    def fail(url, path, **kw):
        raise AssertionError('an area job downloaded an extract')
    monkeypatch.setenv(osm.SHARED, '1')
    monkeypatch.setattr(osm, 'download', fail)
    (tmp_path / 'osm').mkdir()
    (tmp_path / 'osm' / 'a_b.osm.pbf').write_bytes(b'old')
    failed = {}
    got = osm.geofabrik({'geofabrik': ['a/b', 'c/d']}, tmp_path, failed, False)
    assert list(got) == ['a/b'] and got['a/b'][1] == 'cache'
    assert 'not downloaded' in failed['c/d']


def test_a_cached_extract_as_new_as_geofabrik_s_is_not_fetched_again(tmp_path, monkeypatch):
    def fail(url, path, **kw):
        raise AssertionError('downloaded again')
    monkeypatch.delenv(osm.SHARED, raising=False)
    monkeypatch.setattr(osm, 'download', fail)
    monkeypatch.setattr(osm, 'run', lambda cmd: '2026-12-06T21:21:20Z')
    monkeypatch.setattr(osm, 'published', lambda ex: '2026-12-06T21:21:20Z')
    (tmp_path / 'osm').mkdir()
    (tmp_path / 'osm' / 'a_b.osm.pbf').write_bytes(b'x')
    failed = {}
    assert osm.geofabrik({'geofabrik': ['a/b']}, tmp_path, failed, False)['a/b'][1] == 'cache' and not failed


def test_static_places_pin_from_osm_however_old(tmp_path):
    """D21: stations, schools, parks, sights, toilets... pin from OSM alone; shops and EV chargers don't."""
    import datetime
    from builder import categories as C, evidence
    assert C.static({'amenity': 'school', 'name': 'X'}) and C.static({'amenity': 'toilets'})
    assert C.static({'historic': 'castle'}) and C.static({'railway': 'station'}) and C.static({'tourism': 'hotel'})
    assert not C.static({'amenity': 'charging_station'}) and not C.static({'amenity': 'parking'})
    assert not C.static({'amenity': 'bank'}) and not C.static({'shop': 'supermarket'})
    assert not C.static({'leisure': 'garden', 'access': 'private'})
    assert not C.static({'historic': 'memorial', 'memorial': 'plaque'}) and C.static({'historic': 'memorial', 'memorial': 'war_memorial'})
    assert not C.static({'aeroway': 'aerodrome'}) and C.static({'aeroway': 'aerodrome', 'iata': 'SEN'})
    # A station café is not the station; a station with an odd tourism tag still is. Art galleries sell.
    assert not C.static({'amenity': 'cafe', 'railway': 'station'})
    assert C.static({'railway': 'station', 'tourism': 'light_railway', 'name': 'Shore'})
    assert not C.static({'tourism': 'gallery'})
    old = dict(source='osm', ref='osm:n1', source_date='2019-01-01', extra={})
    as_of = datetime.date(2026, 12, 12)
    assert evidence.item(dict(old, tags={'leisure': 'park'}), as_of)['weight'] == 0.6
    assert evidence.item(dict(old, tags={'amenity': 'cafe'}), as_of)['weight'] == 0.35
    # Unnamed toilets and playgrounds get their kind as a name; other unnamed features are skipped.
    f = lambda tags: osm.normalize(dict(type='Feature', geometry=dict(type='Point', coordinates=[0.7, 51.5]),
                                        properties={'@type': 'node', '@id': 1, '@timestamp': '2020-01-01T00:00:00Z', **tags}))
    assert f({'amenity': 'toilets'})['name'] == 'Toilets' and f({'leisure': 'park'}) is None


def test_atp_one_pass_serves_several_countries():
    import io, zipfile
    lines = [b'{"type":"FeatureCollection","dataset_attributes":{"@spider":"s"},"features":[\n']
    pts = [(24.94, 60.17, 'FI', 'Helsinki shop'), (18.07, 59.33, None, 'Stockholm shop'), (10.75, 59.91, 'SE', 'Wrong')]
    for lon, lat, cc, name in pts:
        props = dict(name=name, shop='bakery', **({'addr:country': cc} if cc else {}))
        lines.append(json.dumps(dict(type='Feature', geometry=dict(type='Point', coordinates=[lon, lat]),
                                     properties=props)).encode() + b',\n')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('output/s.geojson', b''.join(lines).rstrip(b',\n') + b']}')
    out = atp.read_zip(io.BytesIO(buf.getvalue()), ['FI', 'SE', 'NO'])
    assert [r['name'] for r in out['FI'][0]] == ['Helsinki shop']
    assert [r['name'] for r in out['SE'][0]] == ['Stockholm shop']
    # Norway's box takes in Stockholm: a point without a country stays until the area's own box drops it.
    # Oslo's point says SE, so it isn't Norway's, and it is outside Sweden's box.
    assert [r['name'] for r in out['NO'][0]] == ['Stockholm shop']


def test_area_box_is_current_only_for_the_same_extracts_box_and_newer_data(tmp_path):
    from builder.common import grow
    region = dict(id='helsinki', bbox=[60.1, 24.8, 60.3, 25.2], halo_m=500, geofabrik=['europe/finland'])
    pbf, meta = osm.box_paths(tmp_path, 'helsinki')
    pbf.parent.mkdir(parents=True)
    pbf.write_bytes(b'x')
    box = [round(x, 6) for x in grow(region['bbox'], region['halo_m'])]
    rec = dict(extract='europe/finland', replication='2026-12-11T20:21:13Z')
    meta.write_text(json.dumps(dict(region='helsinki', box=box, extracts=[rec])))
    assert osm.box_current(region, tmp_path, {'europe/finland': '2026-12-11T20:21:13Z'})
    assert not osm.box_current(region, tmp_path, {'europe/finland': '2026-12-12T20:21:13Z'})
    assert not osm.box_current(region, tmp_path, {'europe/finland': None})
    assert not osm.box_current(dict(region, halo_m=900), tmp_path, {'europe/finland': '2026-12-11T20:21:13Z'})
    key = osm.boxes_key(tmp_path)
    meta.write_text(json.dumps(dict(region='helsinki', box=box, extracts=[dict(rec, replication='2026-12-12T20:00:00Z')])))
    assert osm.boxes_key(tmp_path) != key


def test_gb_only_sources_skip_other_countries():
    from builder.sources import ch, fsa
    region = dict(id='helsinki', country='FI')
    assert fsa.fetch(region, 'cache', 'out')['note'] == 'Great Britain only'
    assert ch.fetch(region, 'cache', 'out')['note'] == 'Great Britain only'
