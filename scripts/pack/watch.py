#!/usr/bin/env python3
"""Source-drift guard and release change file for built POI packs."""
import argparse
import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from visibility import HIDDEN_REASONS, HOUR_FIELDS, has_hours, is_hidden

SHRINK = 0.5
MOVE = 0.2
MOVE_M = 50.0
MANDATORY_STAGES = {'base', 'overture', 'atp'}
CORE = ('total', 'fsa_only', 'osm_only', 'merged', 'with_hours', 'nhs_added', 'ch_added')


def slug(area_id):
    return area_id.replace('/', '-').translate(str.maketrans('äöåÄÖÅ', 'aoaAOA'))


def load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def load_manifest(spec):
    if not spec:
        return None
    if spec.startswith(('http://', 'https://')):
        req = urllib.request.Request(spec, headers={'User-Agent': 'indiemaps-watch/0.1'})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    if not os.path.exists(spec):
        return None
    return load_json(spec)


def known_areas():
    path = Path(__file__).resolve().parent / 'areas.json'
    return set(json.load(open(path))) if path.exists() else None


def load_current(packs_dir):
    out = {}
    root = Path(packs_dir)
    for meta_path in root.rglob('meta.json'):
        packdir = meta_path.parent
        pois_path = packdir / 'pois.json'
        if not pois_path.exists():
            continue
        area = packdir.relative_to(root).as_posix()
        meta = load_json(meta_path)
        counts = dict(meta.get('counts') or {})
        out[area] = {
            'id': area,
            'name': meta.get('name') or area,
            'total': counts.get('total'),
            'counts': counts,
            'stages_ok': meta.get('stages_ok') or [],
            'built_at': meta.get('built_at'),
            'pois': str(pois_path),
            'sources': {k: meta.get(k) for k in (
                'fsa_extract_date', 'overture', 'nhs', 'atp', 'site', 'servicemap', 'ta', 'ch')
                if meta.get(k) is not None},
        }
    return out


def previous_pois(dir_path, area_id):
    if not dir_path:
        return None
    path = Path(dir_path) / (slug(area_id) + '.json')
    if not path.exists():
        return None
    try:
        return load_json(path)
    except Exception as e:
        print(f'previous pack unavailable ({area_id}): {e}', file=sys.stderr)
        return None


def source_value(area, key):
    if key == 'total':
        return area.get('total')
    if key == 'overture_contact_rows':
        return ((area.get('sources') or {}).get('overture') or {}).get('contact_rows_in_bbox')
    return (area.get('counts') or {}).get(key)


def build_complete(area):
    return MANDATORY_STAGES <= set(area.get('stages_ok') or [])


def guard_entry(area, prev, dry_run=False):
    prev = prev or {}
    prev_counts = prev.get('counts') or {}
    comparable = bool(prev_counts)
    complete = build_complete(area)
    metrics = ['total']
    for key in CORE[1:]:
        if key in prev_counts or key in (area.get('counts') or {}):
            metrics.append(key)
    if source_value(prev, 'overture_contact_rows') is not None or source_value(area, 'overture_contact_rows') is not None:
        metrics.append('overture_contact_rows')
    checks = []
    skip = False
    warn = False
    for key in metrics:
        old, now = source_value(prev, key), source_value(area, key)
        if old is None or now is None:
            continue
        if old == 0 and now == 0:
            continue
        delta = (now - old) / old if old else None
        if delta is None:
            note = 'new'
        elif not comparable:
            note = 'bootstrap'
        elif delta < -SHRINK:
            if dry_run:
                note = 'CHECK shrink (dry run)'
                warn = True
            elif not complete:
                note = 'CHECK shrink (incomplete)'
                warn = True
            else:
                note = 'CHECK shrink'
                skip = True
        elif abs(delta) > MOVE:
            note = 'CHECK move'
            warn = True
        else:
            note = 'ok'
        checks.append({'metric': key, 'previous': old, 'current': now,
                       'pct': None if delta is None else round(delta, 4), 'note': note})
    return {'checks': checks, 'skip': skip, 'warn': warn, 'comparable': comparable,
            'complete': complete}


def distance_m(a, b):
    try:
        lat1, lng1 = float(a['lat']), float(a['lng'])
        lat2, lng2 = float(b['lat']), float(b['lng'])
    except (KeyError, TypeError, ValueError):
        return 0.0
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def hidden_reason(p):
    if p.get('position_hazard'):
        return 'position_hazard'
    if p.get('unresolved_why') in HIDDEN_REASONS:
        return p['unresolved_why']
    return ''


def hours_values(p):
    return {k: p[k] for k in HOUR_FIELDS if p.get(k)}


def slim(p):
    return {
        'name': p.get('name'),
        'category': p.get('category'),
        'sources': sorted(p.get('sources') or []),
        'lat': p.get('lat'),
        'lng': p.get('lng'),
        'hidden': is_hidden(p),
        'hidden_reason': hidden_reason(p),
        'search_only': bool(p.get('search_only')),
        'hours': bool(has_hours(p)),
    }


def diff_pack(prev, cur, max_rows):
    old = {p.get('id'): p for p in prev if p.get('id')}
    new = {p.get('id'): p for p in cur if p.get('id')}
    counts = {}
    rows = []
    truncated = False
    for pid in sorted(set(old) | set(new)):
        changes = []
        row = {'id': pid}
        if pid not in old:
            changes.append('appeared')
            row['to'] = slim(new[pid])
        elif pid not in new:
            changes.append('vanished')
            row['from'] = slim(old[pid])
        else:
            o, c = old[pid], new[pid]
            if o.get('name') != c.get('name'):
                changes.append('renamed')
            if is_hidden(o) != is_hidden(c):
                changes.append('hidden' if is_hidden(c) else 'unhidden')
            elif hidden_reason(o) != hidden_reason(c):
                changes.append('hidden_reason')
            if bool(o.get('search_only')) != bool(c.get('search_only')):
                changes.append('search_only_on' if c.get('search_only') else 'search_only_off')
            if has_hours(o) != has_hours(c):
                changes.append('hours_gained' if has_hours(c) else 'hours_lost')
            elif hours_values(o) != hours_values(c):
                changes.append('hours_changed')
            if o.get('category') != c.get('category'):
                changes.append('category')
            if set(o.get('sources') or []) != set(c.get('sources') or []):
                changes.append('sources')
            if distance_m(o, c) > MOVE_M:
                changes.append('moved')
            if changes:
                row['from'] = slim(o)
                row['to'] = slim(c)
        if not changes:
            continue
        counts['changed'] = counts.get('changed', 0) + 1
        for change in changes:
            counts[change] = counts.get(change, 0) + 1
        row['change'] = changes
        if len(rows) < max_rows:
            rows.append(row)
        else:
            truncated = True
    return counts, rows, truncated


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--current', default='packs')
    ap.add_argument('--out', default='dist')
    ap.add_argument('--previous-manifest', default='')
    ap.add_argument('--previous-packs', default='')
    ap.add_argument('--exclude', default='')
    ap.add_argument('--tag', default='')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--max-rows-per-area', type=int, default=5000)
    ap.add_argument('--max-rows', type=int, default=50000)
    a = ap.parse_args(argv)
    dry_run = a.dry_run or os.environ.get('WATCH_DRY', '').lower() in ('1', 'true', 'yes')

    current = load_current(a.current)
    known = known_areas()
    if known:
        current = {k: v for k, v in current.items() if k in known}
    prev_manifest = load_manifest(a.previous_manifest)
    prev_packs = (prev_manifest or {}).get('packs', []) if isinstance(prev_manifest, dict) else []
    prev_by_id = {p.get('id'): p for p in prev_packs if p.get('id')}
    previous_tag = prev_manifest.get('tag') if isinstance(prev_manifest, dict) else None
    bootstrap = prev_manifest is None or not any(p.get('counts') for p in prev_packs)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    skipped, warned, lines, areas = [], [], [], []
    totals = {'areas': 0}
    total_rows = 0

    if not current:
        lines.append('no rebuilt packs')
    for area_id in sorted(current):
        area = current[area_id]
        prev = prev_by_id.get(area_id)
        guard = guard_entry(area, prev, dry_run)
        if guard['skip']:
            skipped.append(area_id)
        if guard['warn']:
            warned.append(area_id)
        for check in guard['checks']:
            old = check['previous']
            now = check['current']
            pct = check['pct']
            pct_s = '' if pct is None else f'{pct * 100:+.1f}%'
            lines.append(f'{area_id:52s} {check["metric"]:22s} {old} -> {now} {pct_s:>8s} {check["note"]}')

        prev_list = previous_pois(a.previous_packs, area_id)
        entry = {
            'id': area_id,
            'previous_total': (prev or {}).get('total'),
            'total': area.get('total'),
            'guard': {'skipped': guard['skip'], 'warned': guard['warn'],
                      'comparable': guard['comparable'], 'complete': guard['complete']},
            'counts': {},
            'changed': [],
            'truncated': False,
        }
        if prev_list is None:
            entry['note'] = 'previous pack unavailable'
        else:
            cur_list = load_json(area['pois'])
            remaining = max(0, min(a.max_rows_per_area, a.max_rows - total_rows))
            counts, rows, truncated = diff_pack(prev_list, cur_list, remaining)
            entry['counts'] = counts
            entry['changed'] = rows
            entry['truncated'] = truncated
            total_rows += len(rows)
            for key, value in counts.items():
                totals[key] = totals.get(key, 0) + value
        totals['areas'] += 1
        areas.append(entry)

    if a.exclude:
        Path(a.exclude).write_text(''.join(f'{x}\n' for x in skipped))
    (out / 'source-watch.txt').write_text('\n'.join(lines) + ('\n' if lines else ''))

    doc = {
        'tag': a.tag,
        'previous_tag': previous_tag,
        'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'bootstrap': bootstrap,
        'dry_run': dry_run,
        'guard': {'skipped': skipped, 'warned': warned},
        'totals': totals,
        'areas': areas,
    }
    with open(out / 'changes.json', 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
    print(f'source watch: {len(current)} areas, {len(skipped)} held, {len(warned)} checked')
    print(f'changes: {out / "changes.json"} ({total_rows} rows)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
