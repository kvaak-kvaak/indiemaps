import csv
import io
import sqlite3
import zipfile

from builder import package, specimens
from builder.common import hav
from builder.sources import osnames


def names_row(**kw):
    r = dict.fromkeys(osnames.HEADER, '')
    r.update(kw)
    return [r[c] for c in osnames.HEADER]


def zip_of(path, files):
    with zipfile.ZipFile(path, 'w') as z:
        for name, rows in files.items():
            buf = io.StringIO()
            csv.writer(buf).writerows(rows)
            z.writestr(name, buf.getvalue())
    return path


def test_open_names_keeps_roads_and_settlements(tmp_path):
    z = zip_of(tmp_path / 'opname_csv_gb.zip', {
        'DOC/OS_Open_Names_Header.csv': [osnames.HEADER],
        'DATA/TQ88.csv': [
            names_row(ID='osgb1', NAME1='Hamlet Court Road', TYPE='transportNetwork', LOCAL_TYPE='Named Road',
                      GEOMETRY_X='585100', GEOMETRY_Y='186000', POSTCODE_DISTRICT='SS0', POPULATED_PLACE='Westcliff-on-Sea',
                      DISTRICT_BOROUGH='Southend-on-Sea'),
            names_row(ID='osgb2', NAME1='Leigh-on-Sea', TYPE='populatedPlace', LOCAL_TYPE='Town',
                      GEOMETRY_X='583900', GEOMETRY_Y='186100', DISTRICT_BOROUGH='Southend-on-Sea'),
            names_row(ID='osgb3', NAME1='Southend Central', TYPE='transportNetwork', LOCAL_TYPE='Railway Station',
                      GEOMETRY_X='588000', GEOMETRY_Y='185700'),
            names_row(ID='SS07LP', NAME1='SS0 7LP', TYPE='other', LOCAL_TYPE='Postcode', GEOMETRY_X='585100', GEOMETRY_Y='186000'),
        ]})
    got = list(osnames.open_names(z))
    assert got == [('osnames:osgb1', 'road', 'Hamlet Court Road', '', 'Westcliff-on-Sea, SS0', 585100.0, 186000.0),
                   ('osnames:osgb2', 'town', 'Leigh-on-Sea', '', 'Southend-on-Sea', 583900.0, 186100.0)]


def test_code_point_postcodes_with_a_position(tmp_path):
    z = zip_of(tmp_path / 'codepo_gb.zip', {
        'Doc/Code-Point_Open_Column_Headers.csv': [['PC', 'PQ', 'EA', 'NO'], ['Postcode', 'Positional_quality_indicator', 'Eastings', 'Northings']],
        'Data/CSV/ss.csv': [['SS0 7LP', '10', '585100', '186000', 'E92000001'],
                            ['SS117AB', '10', '580000', '190000', 'E92000001'],
                            ['SS9 9ZZ', '90', '0', '0', 'E92000001']]})
    got = list(osnames.code_point(z))
    assert [g[2] for g in got] == ['SS0 7LP', 'SS11 7AB'] and got[0][:2] == ('postcode:SS07LP', 'postcode')


def test_grid_to_wgs84():
    # Big Ben: TQ 30268 79644.
    t = osnames.to_table([('x', 'road', 'Bridge Street', '', '', 530268.0, 179644.0)]).to_pylist()[0]
    assert hav(t['lat'], t['lon'], 51.50073, -0.12463) < 15


def test_in_area_keeps_one_of_each_inside():
    region = dict(name='Southend-on-Sea', bbox=[51.5, 0.6, 51.6, 0.9])
    row = lambda ref, kind, name, context, lat=51.55: dict(ref=ref, kind=kind, name=name, alt='', context=context, lat=lat, lon=0.7)
    got = osnames.in_area(region, [row('osnames:a', 'road', 'Hamlet Court Road', 'Westcliff-on-Sea, SS0'),
                                   row('osnames:b', 'road', 'Hamlet Court Road', 'Westcliff-on-Sea, SS0'),
                                   row('osnames:c', 'road', 'Hamlet Court Road', 'Leigh-on-Sea, SS9'),
                                   row('osnames:d', 'road', 'Far Road', '', lat=52.0),
                                   row('postcode:SS07LP', 'postcode', 'SS0 7LP', '')])
    assert [(r['ref'], r['context']) for r in got] == [
        ('postcode:SS07LP', 'Southend-on-Sea'), ('osnames:c', 'Leigh-on-Sea, SS9'), ('osnames:a', 'Westcliff-on-Sea, SS0')]


def test_outside_great_britain_there_are_no_names(tmp_path):
    assert osnames.fetch(dict(country='FI', bbox=[60, 24, 61, 25]), tmp_path, tmp_path)['rows'] == 0
    assert osnames.read(tmp_path / 'names.parquet') == []


NAMES = [dict(ref='postcode:SS07LP', kind='postcode', name='SS0 7LP', alt='', context='Southend-on-Sea', lat=51.54, lon=0.69),
         dict(ref='osnames:2', kind='town', name='Leigh-on-Sea', alt='', context='Southend-on-Sea', lat=51.54, lon=0.65),
         dict(ref='osnames:3', kind='road', name="St Mary's Road", alt='', context='Prittlewell, SS2', lat=51.55, lon=0.71),
         dict(ref='osnames:4', kind='road', name='Park Road', alt='', context='Westcliff-on-Sea, SS0', lat=51.54, lon=0.69)]


def test_names_are_a_table_of_their_own(tmp_path):
    info = package.search_db([], tmp_path / 'x-search.db', 'b1', NAMES)
    assert info['names'] == 4
    db = sqlite3.connect(tmp_path / 'x-search.db')
    find = lambda q: [r[0] for r in db.execute(
        'SELECT n.name FROM names_search s JOIN names n ON n.rowid=s.docid WHERE names_search MATCH ?', (q,))]
    assert find('"ss07*"') == ['SS0 7LP'] and find('"ss0*" "7l*"') == ['SS0 7LP']
    assert find('"leighonsea*"') == ['Leigh-on-Sea'] and find('"marys*"') == ["St Mary's Road"]
    # Nothing in places, so the category buttons and stop placement never see a street.
    assert db.execute('SELECT count(*) FROM places').fetchone()[0] == 0
    assert dict(db.execute('SELECT key, value FROM metadata'))['names'] == '4'


def test_name_search_case():
    case = dict(name_search=dict(finds='SS0 7LP', kind='postcode', queries=['ss07lp', 'SS0 7LP', 'ss0 7l']))
    assert specimens.check(case, [], NAMES)[0] == 'pass'
    assert specimens.check(dict(name_search=dict(finds='SS0 7LP', queries=['ss0 7lq'])), [], NAMES)[0] == 'fail'
    assert specimens.check(case, [], [])[0] == 'fail'
    assert specimens.check(case, [], None)[0] == 'not_found'
