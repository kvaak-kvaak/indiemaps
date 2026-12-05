#!/usr/bin/env python3
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch


def poi(pid, name, lat=51.54, lng=0.71, sources=None, **kw):
    return {'id': pid, 'name': name, 'lat': lat, 'lng': lng,
            'sources': sources or ['fsa'], **kw}


def counts(total=100, scale=1.0):
    return {'total': total, 'fsa_only': int(60 * scale), 'osm_only': int(40 * scale),
            'merged': int(20 * scale), 'with_hours': int(10 * scale),
            'nhs_added': int(10 * scale), 'ch_added': int(10 * scale)}


def write_pack(root, area, pois, cnt, stages=('base', 'overture', 'atp')):
    d = Path(root) / area
    d.mkdir(parents=True)
    meta = {'name': area, 'counts': cnt, 'stages_ok': list(stages),
            'built_at': '2026-11-01T00:00:00Z'}
    (d / 'meta.json').write_text(json.dumps(meta))
    (d / 'pois.json').write_text(json.dumps(pois))


def write_prev(root, area, pois):
    Path(root).mkdir(parents=True, exist_ok=True)
    (Path(root) / (watch.slug(area) + '.json')).write_text(json.dumps(pois))


def test_guard():
    with tempfile.TemporaryDirectory() as tmp:
        area = 'eu/gb/test'
        old = counts()
        cases = [
            ('shrink', counts(40, 0.4), True, ('base', 'overture', 'atp')),
            ('half', counts(50, 0.5), False, ('base', 'overture', 'atp')),
            ('move', counts(70, 0.7), False, ('base', 'overture', 'atp')),
            ('incomplete', counts(40, 0.4), False, ('base',)),
        ]
        for name, now_counts, want_skip, stages in cases:
            root = Path(tmp) / name
            write_pack(root, area, [poi('x', 'X')], now_counts, stages)
            cur = watch.load_current(root)[area]
            prev = {'id': area, 'total': 100, 'counts': old}
            g = watch.guard_entry(cur, prev)
            assert g['skip'] is want_skip, (name, g)
            if name == 'move':
                assert g['warn'] is True
            if name == 'incomplete':
                assert g['warn'] is True and g['complete'] is False
        root = Path(tmp) / 'bootstrap'
        write_pack(root, area, [poi('x', 'X')], counts(10, 0.1))
        cur = watch.load_current(root)[area]
        g = watch.guard_entry(cur, {'id': area, 'total': 100})
        assert g['skip'] is False and g['comparable'] is False
        assert any(c['note'] == 'bootstrap' for c in g['checks'])


def test_diff():
    old = [
        poi('same', 'Same'),
        poi('rename', 'Old Name'),
        poi('move', 'Move'),
        poi('hidden', 'Hide'),
        poi('unhidden', 'Show', position_hazard='seafront'),
        poi('hours', 'Hours'),
        poi('search', 'Search'),
        poi('vanish', 'Gone'),
        poi('cat', 'Cat', category='cafe'),
        poi('src', 'Src', sources=['fsa']),
    ]
    new = [
        poi('same', 'Same'),
        poi('rename', 'New Name'),
        poi('move', 'Move', lat=51.541),
        poi('hidden', 'Hide', position_hazard='seafront'),
        poi('unhidden', 'Show'),
        poi('hours', 'Hours', opening_hours_osm='Mo-Fr 09:00-17:00'),
        poi('search', 'Search', search_only=True),
        poi('appear', 'New'),
        poi('cat', 'Cat', category='restaurant'),
        poi('src', 'Src', sources=['fsa', 'osm']),
    ]
    c, rows, truncated = watch.diff_pack(old, new, 1000)
    for key in ('appeared', 'vanished', 'renamed', 'moved', 'hidden', 'unhidden',
                'hours_gained', 'search_only_on', 'category', 'sources'):
        assert c.get(key) == 1, (key, c)
    assert c['changed'] == 10
    assert len(rows) == 10 and truncated is False
    moved = next(r for r in rows if r['id'] == 'move')
    assert 'moved' in moved['change']
    assert watch.diff_pack(old, new, 2)[2] is True


def test_main():
    area = 'eu/gb/england/essex/southend-on-sea'
    old_list = [poi('a', 'A'), poi('b', 'B')]
    new_list = [poi('a', 'A'), poi('c', 'C')]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        packs, prev, out = tmp / 'packs', tmp / 'prev', tmp / 'out'
        write_pack(packs, area, new_list, counts(2, 0.02))
        write_prev(prev, area, old_list)
        manifest = {'tag': 'test', 'packs': [{'id': area, 'total': 100, 'counts': counts(1)}]}
        (prev / 'manifest.json').write_text(json.dumps(manifest))
        skip = tmp / 'skip.txt'
        args = ['--current', str(packs), '--out', str(out), '--previous-manifest',
                str(prev / 'manifest.json'), '--previous-packs', str(prev),
                '--exclude', str(skip), '--tag', 'test']
        assert watch.main(args) == 0
        assert skip.read_text().strip() == area
        doc = json.loads((out / 'changes.json').read_text())
        assert doc['guard']['skipped'] == [area]
        assert doc['totals']['appeared'] == 1 and doc['totals']['vanished'] == 1
        assert 'CHECK shrink' in (out / 'source-watch.txt').read_text()

        assert watch.main(args + ['--dry-run']) == 0
        assert skip.read_text() == ''
        doc = json.loads((out / 'changes.json').read_text())
        assert doc['dry_run'] is True and doc['guard']['skipped'] == []

        bootstrap = {'tag': 'test', 'packs': [{'id': area, 'total': 100}]}
        (prev / 'manifest.json').write_text(json.dumps(bootstrap))
        assert watch.main(args) == 0
        assert skip.read_text() == ''
        doc = json.loads((out / 'changes.json').read_text())
        assert doc['bootstrap'] is True


if __name__ == '__main__':
    test_guard()
    test_diff()
    test_main()
    print('watch_test: ok')
