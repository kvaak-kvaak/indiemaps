"""The shared OSM download: extracts three at a time, none started past the time budget (14 Dec)."""
import threading
import time

from builder import prepare
from builder.sources import osm


def fake(monkeypatch, tmp_path, delay=0.2, broken=()):
    live, peak, lock = [0], [0], threading.Lock()

    def geofabrik(region, cache, failed, forced):
        ex = region['geofabrik'][0]
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
        time.sleep(delay)
        with lock:
            live[0] -= 1
        if ex in broken:
            failed[ex] = 'refused'
            return {}
        pbf = tmp_path / (ex.replace('/', '_') + '.pbf')
        pbf.write_text('x')
        return {ex: (pbf, 'url')}

    cut = []
    monkeypatch.setattr(osm, 'published', lambda ex: '2026-12-21T20:00:00Z')
    monkeypatch.setattr(osm, 'box_current', lambda r, c, p: False)
    monkeypatch.setattr(osm, 'geofabrik', geofabrik)
    monkeypatch.setattr(osm, 'record', lambda ex, pbf, url: {'extract': ex})
    monkeypatch.setattr(osm, 'cut_box', lambda r, got, rec, cache: cut.append(r['id']))
    return peak, cut


REGIONS = [{'id': f'a{i}', 'geofabrik': [f'europe/x{i}']} for i in range(5)]


def test_three_at_once_and_failures_returned(monkeypatch, tmp_path):
    peak, cut = fake(monkeypatch, tmp_path, broken=('europe/x2',))
    missing = prepare.boxes(REGIONS, tmp_path)
    assert peak[0] == 3 and missing == ['europe/x2'] and sorted(cut) == ['a0', 'a1', 'a3', 'a4']
    assert not list(tmp_path.glob('*.pbf'))


def test_nothing_starts_past_the_budget(monkeypatch, tmp_path):
    peak, cut = fake(monkeypatch, tmp_path, delay=0.5)
    missing = prepare.boxes(REGIONS, tmp_path, budget_min=0.3 / 60, workers=2)
    assert len(cut) == 2 and len(missing) == 3
