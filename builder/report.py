"""Build report: counts, links, answer key, named cases and the position sample (PLAN 5.3, 5.4)."""
import collections
import statistics

from builder.common import hav

REVIEW_M = 25


def positions(places):
    """Distances between OSM's pin and each other source's position for the same place."""
    dist = collections.defaultdict(list)
    review = []
    for p in places:
        if not p['in_region']:
            continue
        osm = [x for x in p['positions'] if x['source'] == 'osm']
        if not osm:
            continue
        o = osm[0]
        for x in p['positions']:
            if x['source'] == 'osm':
                continue
            d = hav(o['lat'], o['lon'], x['lat'], x['lon'])
            dist[x['source']].append(d)
            if d > REVIEW_M:
                review.append(dict(place=p['id'], name=p['name'], other=x['ref'], source=x['source'], metres=round(d, 1),
                                   osm=[o['lon'], o['lat']], other_at=[x['lon'], x['lat']], osm_precision=o['precision']))
    summary = {}
    for src, ds in dist.items():
        ds.sort()
        q = statistics.quantiles(ds, n=20) if len(ds) >= 2 else ds
        summary[src] = dict(pairs=len(ds), median_m=round(statistics.median(ds), 1), p90_m=round(q[17], 1) if len(q) > 17 else None,
                            over_25m=sum(d > REVIEW_M for d in ds), over_100m=sum(d > 100 for d in ds))
    review.sort(key=lambda r: -r['metres'])
    return summary, review


def review_geojson(review):
    feats = []
    for r in review:
        props = {k: v for k, v in r.items() if k not in ('osm', 'other_at')}
        feats.append(dict(type='Feature', properties=dict(props, role='osm'), geometry=dict(type='Point', coordinates=r['osm'])))
        feats.append(dict(type='Feature', properties=dict(props, role=r['source']), geometry=dict(type='Point', coordinates=r['other_at'])))
        feats.append(dict(type='Feature', properties=dict(props, role='gap'), geometry=dict(type='LineString', coordinates=[r['osm'], r['other_at']])))
    return dict(type='FeatureCollection', features=feats)


def summary(region, snapshots, stats, places, audit, key, cases, pos):
    core = [p for p in places if p['in_region']]
    return dict(
        region=region['id'], snapshots=snapshots, stats=stats,
        places=dict(total_built=len(places), in_region=len(core), halo_dropped=len(places) - len(core),
                    by_anchor=dict(collections.Counter(p['id'].split(':')[0] for p in core)),
                    by_status=dict(collections.Counter(p['status'] for p in core)),
                    by_sources=dict(collections.Counter('+'.join(p['sources']) for p in core).most_common(12)),
                    with_hours=sum('opening_hours' in p['fields'] for p in core),
                    with_phone=sum('phone' in p['fields'] for p in core),
                    with_website=sum('website' in p['fields'] for p in core)),
        audit=dict(collections.Counter(a['reason'] for a in audit)),
        answer_key={k: v for k, v in key.items() if not k.endswith('_examples')},
        specimens=dict(collections.Counter(c['status'] for c in cases)), specimen_results=cases,
        positions=pos,
    )


def markdown(s, key):
    p = s['places']
    lines = [f"# Build report: {s['region']}", '', '## Sources', '', '| Source | Date | Rows | Notes |', '|---|---|---|---|']
    for name, snap in s['snapshots'].items():
        note = snap.get('error') or snap.get('note') or snap.get('release') or snap.get('run') or ''
        if 'fallback' in snap:
            fb = snap['fallback']
            note = f"older copy from {fb['fetched']} ({fb['age_days']} days); today: {fb.get('error', '')[:100]}"
        lines.append(f"| {name} | {snap.get('date', '')} | {snap.get('rows', '')} | {note} |")
    lines += ['', '## Places', '', f"- In the region: **{p['in_region']}** ({p['halo_dropped']} in the halo belong to neighbours).",
              f"- Anchored on: {p['by_anchor']}", f"- Status: {p['by_status']}",
              f"- With hours {p['with_hours']}, phone {p['with_phone']}, website {p['with_website']}.",
              f"- Source mixes: {p['by_sources']}", '', '## Links', '']
    for src, st in s['stats'].items():
        lines.append(f'- **{src}**: {st}')
    k = s['answer_key']
    lines += ['', '## Answer key (OSM fhrs:id, matcher alone)', '',
              f"- Pairs {k['pairs']}: found {k['found']}, wrong {k['wrong']}, missed {k['missed']} "
              f"({k['missed_names_unrelated']} of them with unrelated names, likely stale ids).",
              f"- Recall {k['recall']}, precision {k['precision']}. OSM ids not in the register: {k['stale_ids']}.",
              f"- Wrong links by cause: {k.get('wrong_by_cause', {})} (key: OSM's id is on a venue of another "
              "name; duplicate: the link found a second place of the expected venue).", '']
    if key.get('wrong_examples'):
        lines += ['Wrong links:', ''] + [f"- [{w.get('cause', '')}] {w['fsa_name']} → {w['got_name']} ({w['rule']}, {w['metres']} m); "
                                         f"expected {w.get('expected_name', '')} ({w['expected']})" for w in key['wrong_examples'][:15]] + ['']
    lines += ['## Named cases', '', '| Case | Result | Detail |', '|---|---|---|']
    lines += [f"| {c['id']} | {c['status']} | {c['detail']} |" for c in s['specimen_results']]
    lines += ['', '## Positions against OSM', '', '| Source | Pairs | Median m | 90th pct m | > 25 m | > 100 m |', '|---|---|---|---|---|---|']
    for src, v in s['positions'].items():
        lines.append(f"| {src} | {v['pairs']} | {v['median_m']} | {v['p90_m']} | {v['over_25m']} | {v['over_100m']} |")
    lines += ['', 'Pairs over 25 m are in `positions-review.geojson` and `positions-review.csv` for reading.', '',
              '## Audit (not in the places file)', '', f"{s['audit']}"]
    return '\n'.join(lines) + '\n'
