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


def test_rank_sets_a_minzoom_for_every_pin():
    places, *_ = assemble.build(REGION, rows(), AS_OF, 0.77)
    feats = package.rank([package.feature(p) for p in places if p['in_region']])
    assert feats and all(12 <= f['tippecanoe']['minzoom'] <= 17 for f in feats)
    assert all(f['properties']['class'] and f['properties']['icon'].startswith('vela-poi-') for f in feats)
