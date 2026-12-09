import datetime
import json

import pytest

from builder import lastgood, prepare

DAY = datetime.date(2026, 12, 14)


def source(inputs, rows=5, fail=0):
    calls = []

    def fn():
        calls.append(1)
        if len(calls) <= fail:
            raise OSError('refused')
        (inputs / 'fsa.parquet').write_text(f'rows {rows}')
        return dict(source='fsa', rows=rows)
    return fn, calls


def test_answer_is_kept_as_last_good(tmp_path):
    inputs, last = tmp_path / 'in', tmp_path / 'last'
    inputs.mkdir()
    fn, calls = source(inputs, fail=2)
    snap = lastgood.fetch('fsa', fn, inputs, last, DAY, sleep=lambda s: None)
    assert snap == dict(source='fsa', rows=5) and len(calls) == 3
    assert (last / 'fsa.parquet').read_text() == 'rows 5'
    assert json.loads((last / 'fsa.json').read_text())['fetched'] == '2026-12-14'


def test_three_failures_use_the_last_good_copy(tmp_path):
    inputs, last = tmp_path / 'in', tmp_path / 'last'
    inputs.mkdir()
    lastgood.fetch('fsa', source(inputs)[0], inputs, last, DAY - datetime.timedelta(days=7), sleep=lambda s: None)
    (inputs / 'fsa.parquet').write_text('partial')
    fn, calls = source(inputs, fail=9)
    snap = lastgood.fetch('fsa', fn, inputs, last, DAY, sleep=lambda s: None)
    assert len(calls) == 3 and 'error' not in snap and snap['rows'] == 5
    assert snap['fallback']['age_days'] == 7 and 'refused' in snap['fallback']['error']
    assert (inputs / 'fsa.parquet').read_text() == 'rows 5'
    assert lastgood.stale(dict(fsa=snap)) == ['fsa (7 days old: OSError: refused)']


@pytest.mark.parametrize('saved_days_ago, expect', [(None, 'refused'), (40, 'past 35')])
def test_no_usable_copy_is_an_error(tmp_path, saved_days_ago, expect):
    inputs, last = tmp_path / 'in', tmp_path / 'last'
    inputs.mkdir()
    if saved_days_ago:
        lastgood.fetch('fsa', source(inputs)[0], inputs, last, DAY - datetime.timedelta(days=saved_days_ago), sleep=lambda s: None)
    snap = lastgood.fetch('fsa', source(inputs, fail=9)[0], inputs, last, DAY, sleep=lambda s: None)
    assert expect in snap['error']


def test_publish_lists_older_copies_without_holding_back(tmp_path):
    built = tmp_path / 'built'
    d = built / 'a-build'
    (d / 'app').mkdir(parents=True)
    e = dict(id='indiemaps-a-test', pins=1000, search=dict(records=10))
    (d / 'app' / 'manifest.json').write_text(json.dumps(dict(regions=[e], attribution='x')))
    (d / 'app' / 'a-search.db.gz').write_bytes(b'x')
    snaps = dict(fsa=dict(rows=5, fallback=dict(fetched='2026-12-07', age_days=7, error='OSError: refused')))
    (d / 'report.json').write_text(json.dumps(dict(snapshots=snaps)))
    (d / 'PASSED').write_text('')
    out = tmp_path / 'out'
    prepare.publish(built, None, out, 'build-40')
    problems = (out / 'problems.md').read_text()
    assert 'Areas held back' not in problems and '**a**: fsa (7 days old: OSError: refused)' in problems
    assert json.loads((out / 'manifest.json').read_text())['regions'][0]['pins'] == 1000
