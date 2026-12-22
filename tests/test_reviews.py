"""The review cut: read in memory, linked like a register, only filling gaps (D4, D6, D7, D27)."""
import io
import tarfile

import pyarrow as pa
import pyarrow.parquet as pq

from builder import assemble, package
from builder.sources import reviews

from tests.test_assemble import AS_OF, REGION, osm, rows

CUT = dict(price_level='€€-€€€', cuisines=['Italian', 'Pizza'], kinds=[], diets=['vegetarian', 'vegan'],
           amenities=['wheelchair_accessible', 'outdoor_seating', 'street_parking'], meals=['Dinner'], keywords=[],
           hours_json='{"Mon": ["11:00-22:00"]}', badge='recommended')


def cut_tar(records, country='England'):
    buf = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(records), buf)
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w') as t:
        info = tarfile.TarInfo(f'ta-v2/country={country}/part.parquet')
        info.size = len(buf.getvalue())
        t.addfile(info, io.BytesIO(buf.getvalue()))
    return out.getvalue()


def rec(name, lat, lon, **kw):
    return {**dict(name=name, address='1 High St', city='Southend', lat=lat, lon=lon, has_coords=True), **CUT, **kw}


def test_rows_in_the_box_and_country_only():
    tar = cut_tar([rec('Papitos', 51.54, 0.71), rec('Far Away', 53.0, -2.0), rec('No Position', 51.54, 0.71, has_coords=False)])
    got = reviews.rows_from(tar, ('England',), REGION['bbox'])
    assert [r['name'] for r in got] == ['Papitos'] and got[0]['extra']['cut']['badge'] == 'recommended'
    assert reviews.rows_from(tar, ('Wales',), REGION['bbox']) == []


def test_no_key_no_enrichment(monkeypatch):
    monkeypatch.delenv(reviews.KEY_ENV, raising=False)
    assert reviews.load(dict(REGION, country='GB'), '/nonexistent') == ([], dict(source='reviews', rows=0, note='no key here: no review enrichment'))


def test_gap_fill_links_without_joining_and_keeps_better_sources():
    r = rows()
    r['osm'] = [dict(x, tags=dict(x['tags'], cuisine='mexican', wheelchair='no')) if x['ref'] == 'osm:n1' else x for x in r['osm']]
    cut = reviews.rows_from(cut_tar([rec('Papitos', 51.54, 0.71), rec('Tesco Express', 51.55, 0.72),
                                     rec('Tesco Express', 51.55, 0.72, badge='okay')]), ('England',), REGION['bbox'])
    places, _, stats, _ = assemble.build(REGION, r, AS_OF, 0.77, reviews=cut)
    by = {p['id']: p for p in places}
    e = by['osm:n1']['enrichment']
    assert e['scores'] == {'wilson': 80} and e['data']['vegan_options'] == 'Y' and e['data']['feat_outdoor'] is True
    assert 'cuisines' not in e['data'] and 'feat_wheelchair' not in e['data'] and e['data']['feat_parking'] is True
    assert e['data']['original_open_hours'] == '{"Mon": ["11:00-22:00"]}'
    assert not any(ref.startswith('review:') for p in places for ref in p['refs'])
    assert 'enrichment' not in by['osm:n3'] and stats['reviews']['ambiguous'] == 1
    rec_ = package.details(by['osm:n1'])
    assert rec_['enrichment']['scores']['wilson'] == 80 and 'vegan' in package.search_words(rec_)


def test_hours_from_a_better_source_win():
    r = rows()
    r['osm'] = [dict(x, opening_hours='Mo-Su 12:00-22:00') if x['ref'] == 'osm:n1' else x for x in r['osm']]
    cut = reviews.rows_from(cut_tar([rec('Papitos', 51.54, 0.71)]), ('England',), REGION['bbox'])
    places, _, _, _ = assemble.build(REGION, r, AS_OF, 0.77, reviews=cut)
    assert 'original_open_hours' not in {p['id']: p for p in places}['osm:n1']['enrichment']['data']
