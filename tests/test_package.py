import gzip
import json
import sqlite3

from builder import package
from test_assemble import AS_OF, REGION, rows

from builder import assemble


def test_export_writes_app_files_in_freshs_format(tmp_path):
    places, *_ = assemble.build(REGION, rows(), AS_OF, 0.77)
    entry, stats = package.export(dict(REGION, name='Test'), places, tmp_path, rev=7, base_url='https://example.org/x/')
    assert entry['rev'] == 7 and entry['details']['url'] == 'https://example.org/x/test-details.db.gz'
    db = tmp_path / 'test-details.db'
    db.write_bytes(gzip.decompress((tmp_path / entry['details']['file']).read_bytes()))
    con = sqlite3.connect(db)
    payloads = {i: json.loads(p) for i, p in con.execute('SELECT id, payload FROM place_details')}
    tesco = payloads['osm:n3']
    assert tesco['fields']['hours'] == 'Mo-Su 06:00-23:00' and tesco['position']['lng'] == 0.72
    assert tesco['browse_status'] == 'map' and 'osm:n1' in payloads
    assert stats['records'] == len(payloads) == entry['details']['records']
    s = sqlite3.connect(tmp_path / 'test-search.db')
    hits = s.execute("SELECT p.id FROM search JOIN places p ON p.rowid = search.docid WHERE search MATCH 'tesc*'").fetchall()
    assert ('osm:n3',) in hits


def pin(i, tags, lat=51.5, lon=-.13, wilson=None, **fields):
    return package.feature(dict(id=f'x:{i:04}', name=f'Place {i}', tags=tags, position=dict(lat=lat, lon=lon, source='osm'),
                                fields={k: dict(value=v) for k, v in fields.items()},
                                enrichment=dict(scores=dict(wilson=wilson)) if wilson else None))


def test_known_places_show_before_offices_whatever_their_id():
    office = [pin(i, dict(office='company'), website='https://a.example') for i in range(40)]
    bare = [pin(100 + i, dict(amenity='restaurant')) for i in range(40)]
    good = pin(900, dict(amenity='restaurant'), wilson=90, website='https://b.example', opening_hours='Mo-Su 10:00-22:00')
    ranked = package.rank(office + bare + [good])
    assert ranked[0] is good and good['tippecanoe']['minzoom'] == 14
    assert min(f['properties']['rank'] for f in office) > min(f['properties']['rank'] for f in bare)


def test_a_street_of_restaurants_still_shows_other_places():
    food = [pin(i, dict(amenity='restaurant'), website='https://a.example') for i in range(60)]
    shops = [pin(200 + i, dict(shop='books')) for i in range(10)]
    early = [f for f in package.rank(food + shops) if f['tippecanoe']['minzoom'] <= 15]
    assert {f['properties']['group'] for f in early} == {'food', 'shop'}


def test_a_busy_block_does_not_show_everything_at_once():
    feats = package.rank([pin(i, dict(amenity='cafe')) for i in range(300)])
    shown = lambda z: sum(f['tippecanoe']['minzoom'] <= z for f in feats)
    assert shown(15) == 8 and shown(16) == 24 and shown(17) == 300


def test_rank_sets_a_minzoom_for_every_pin():
    places, *_ = assemble.build(REGION, rows(), AS_OF, 0.77)
    feats = package.rank([package.feature(p) for p in places if p['in_region']])
    assert feats and all(12 <= f['tippecanoe']['minzoom'] <= 17 for f in feats)
    assert all(f['properties']['class'] and f['properties']['icon'].startswith('vela-poi-') for f in feats)
