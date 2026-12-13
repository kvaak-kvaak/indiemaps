import json

from builder import prepare


def entry(area, build, pins=1000, records=2000, names=500):
    url = f'https://example.org/download/build-{build}/'
    return dict(id=f'indiemaps-{area}-test', url=url + f'{area}.pmtiles', pins=pins,
                details=dict(url=url + f'{area}-details.db.gz'), search=dict(url=url + f'{area}-search.db.gz', records=records, names=names))


def area_dir(built, area, e, passed=True, report=None):
    d = built / f'{area}-build'
    (d / 'app').mkdir(parents=True)
    (d / 'app' / 'manifest.json').write_text(json.dumps(dict(regions=[e], attribution='x')))
    (d / 'app' / f'{area}-search.db.gz').write_bytes(b'x')
    (d / 'report.json').write_text(json.dumps(report or {}))
    if passed:
        (d / 'PASSED').write_text('')


def run(tmp_path, monkeypatch, accept=''):
    built = tmp_path / 'built'
    prev = tmp_path / 'prev.json'
    prev.write_text(json.dumps(dict(regions=[entry(a, 29) for a in ('a', 'b', 'c', 'd')], attribution='x')))
    area_dir(built, 'a', entry('a', 30, pins=990))
    area_dir(built, 'b', entry('b', 30, pins=600))
    area_dir(built, 'c', entry('c', 30), passed=False,
             report=dict(snapshots=dict(names=dict(error='boom')), specimen_results=[dict(id='postcode-x', status='fail')]))
    area_dir(built, 'd', entry('d', 30, names=300))
    monkeypatch.setenv('ACCEPT', accept)
    out = tmp_path / 'out'
    prepare.publish(built, prev, out, 'build-30')
    man = {e['id']: e for e in json.loads((out / 'manifest.json').read_text())['regions']}
    return {k.split('-')[1]: e['pins'] for k, e in man.items()}, (out / 'problems.md').read_text(), out


def test_a_sharp_drop_keeps_the_live_version(tmp_path, monkeypatch):
    pins, problems, out = run(tmp_path, monkeypatch)
    assert pins == {'a': 990, 'b': 1000, 'c': 1000, 'd': 1000}
    assert '**b**: pins fell from 1000 to 600' in problems
    assert '**c**: failed: postcode-x, names' in problems
    assert '**d**: streets and postcodes fell from 500 to 300' in problems and '**a**' not in problems
    assert not (out / 'files' / 'b-search.db.gz').exists() and (out / 'files' / 'a-search.db.gz').exists()


def test_a_drop_accepted_by_hand_is_published(tmp_path, monkeypatch):
    pins, problems, _ = run(tmp_path, monkeypatch, accept='b d')
    assert pins['b'] == 600 and '**b**' not in problems and '**d**' not in problems


def test_credits_join_every_area_and_the_last_manifest(tmp_path):
    built = tmp_path / 'built'
    area_dir(built, 'helsinki', entry('helsinki', 30))
    area_dir(built, 'southend', entry('southend', 30))
    (built / 'helsinki-build' / 'app' / 'manifest.json').write_text(json.dumps(dict(
        regions=[entry('helsinki', 30)], attribution='OpenStreetMap contributors (ODbL); City of Helsinki Service Map (CC BY 4.0)')))
    (built / 'southend-build' / 'app' / 'manifest.json').write_text(json.dumps(dict(
        regions=[entry('southend', 30)], attribution='OpenStreetMap contributors (ODbL); Food Standards Agency (OGL)')))
    prev = tmp_path / 'prev.json'
    prev.write_text(json.dumps(dict(regions=[entry('paris', 29)], attribution='OpenStreetMap contributors (ODbL); AllThePlaces (CC0)')))
    prepare.publish(built, prev, tmp_path / 'out', 'build-30')
    got = json.loads((tmp_path / 'out' / 'manifest.json').read_text())['attribution']
    assert got == ('OpenStreetMap contributors (ODbL); City of Helsinki Service Map (CC BY 4.0); '
                   'Food Standards Agency (OGL); AllThePlaces (CC0)')
