"""Crawl venues' own websites for hours, menu links, socials and liveness. Actions only (D1).

    python -m builder.crawl.run --places places.jsonl.gz --previous site.jsonl.gz \
        --dead dead.json --out out/crawl [--max-age 30] [--limit N]

Targets are in-region places with a website that aren't chains (no AllThePlaces
member, and a host shared by fewer than CHAIN_HOSTS places), one visit per URL.
Results younger than --max-age days are reused; everything else is crawled again,
which is also the monthly liveness check. Output keeps facts only: hours strings,
links and status, never page copy (OG README, trust model).
"""
import argparse
import collections
import concurrent.futures
import datetime
import gzip
import json
import time
import urllib.parse
from pathlib import Path

from builder.common import actions_only, write_json
from builder.crawl import sitehours as S

CHAIN_HOSTS = 3
BLOCKED = {401, 403, 429, 503}
VERSION = 2  # 2: address on page, closure notices, parked domains (6 Dec). Older rows are crawled again.


def host(url):
    h = urllib.parse.urlsplit(url).hostname or ''
    return h[4:] if h.startswith('www.') else h


def targets(places):
    """{url: {name, postcode, place_ids}} for independents with an own website."""
    by_host = collections.Counter()
    picked = {}
    for p in places:
        site = (p['fields'].get('website') or {}).get('value')
        if not site or p.get('status') == 'closed' or 'atp' in p['sources']:
            continue
        if not site.startswith(('http://', 'https://')):
            site = 'https://' + site
        by_host[host(site)] += 1
        t = picked.setdefault(site, dict(name=p['name'], postcode=(p['fields'].get('postcode') or {}).get('value'),
                                         street=(p['fields'].get('street') or {}).get('value'), place_ids=[]))
        t['place_ids'].append(p['id'])
    return {u: t for u, t in picked.items() if by_host[host(u)] < CHAIN_HOSTS}


def hours_text(h):
    """The OSM opening_hours string from a verdict ({osm, method, kind}) or a plain string."""
    return (h.get('osm') if isinstance(h, dict) else h) or None


def upgrade(r):
    """Rows from the first crawl (6 Dec) stored hours as dicts."""
    if isinstance(r.get('hours'), dict):
        r['hours_method'] = r['hours'].get('method')
    r['hours'], r['hours_alt'] = hours_text(r.get('hours')), hours_text(r.get('hours_alt'))
    return r


def compact(url, t, res):
    """The facts kept from one crawl result."""
    first = (res.get('pages') or [{}])[0]
    status = first.get('status')
    error = first.get('error') or res.get('error')
    extras = res.get('extras') or {}
    state = res.get('page_state')
    return dict(
        v=VERSION, url=url, host=host(url), place_ids=t['place_ids'], name=t['name'], crawled_at=res.get('crawled_at'),
        fetch_ok=bool(res.get('fetch_ok')), skipped=res.get('skipped'), status=status, error=(error or None) and str(error)[:160],
        dead=res.get('skipped') == 'dead-domain' or state == 'parked' or bool(error and any(
            k in str(error).lower() for k in ('name or service not known', 'nodename nor servname', 'no address associated',
                                              'connection refused', 'certificate verify failed'))),
        blocked=status in BLOCKED, name_on_page=bool(res.get('name_on_page')),
        identity_match=bool(res.get('identity_match')),
        hours=hours_text(res.get('hours_primary')), hours_alt=hours_text(res.get('hours_alt')),
        hours_method=res['hours_primary'].get('method') if isinstance(res.get('hours_primary'), dict) else None,
        hours_conflict=bool(res.get('internal_conflict')), hours_jsonld=bool(res.get('jsonld')),
        js_required=bool(res.get('js_required')),
        address_match=res.get('address_match'), closed_notice=res.get('closed_notice'), page_state=state,
        menu=[m['url'] for m in (extras.get('menu') or [])][:3], socials=res.get('socials') or {},
    )


def read_jsonl(path):
    try:
        with gzip.open(path, 'rt') as f:
            return [json.loads(line) for line in f]
    except (OSError, EOFError):
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--places', required=True)
    ap.add_argument('--previous', default='')
    ap.add_argument('--dead', default='')
    ap.add_argument('--out', required=True)
    ap.add_argument('--max-age', type=int, default=30)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--budget-min', type=float, default=60, help='stop starting new sites after this many minutes')
    a = ap.parse_args()
    actions_only()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    places = read_jsonl(a.places)
    want = targets(places)
    today = datetime.date.today()
    keep, todo = [], []
    prev = {r['url']: upgrade(r) for r in read_jsonl(a.previous)} if a.previous else {}
    for url, t in want.items():
        r = prev.get(url)
        fresh = r and r.get('v') == VERSION and r.get('fetch_ok') and r.get('crawled_at') and \
            (today - datetime.date.fromisoformat(r['crawled_at'])).days <= a.max_age
        if fresh:
            keep.append(dict(r, place_ids=t['place_ids'], name=t['name']))
        else:
            todo.append((url, t))
    if a.limit:
        todo = todo[:a.limit]
    if a.dead:
        try:
            S._DEAD = json.loads(Path(a.dead).read_text())
        except (OSError, ValueError):
            S._DEAD = {}
    print(f'{len(want)} sites: {len(keep)} kept from the last crawl, {len(todo)} to crawl', flush=True)
    start, rows = time.time(), []

    def one(item):
        url, t = item
        if time.time() - start > a.budget_min * 60:
            return None
        return compact(url, t, S.process(dict(name=t['name'], website=url, postcode=t['postcode'], street=t.get('street'))))

    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as ex:
        for i, r in enumerate(ex.map(one, todo), 1):
            if r:
                rows.append(r)
            if i % 100 == 0:
                print(f'{i}/{len(todo)}', flush=True)
    left = len(todo) - len(rows)
    allrows = keep + rows
    with gzip.open(out / 'site.jsonl.gz', 'wt') as f:
        for r in sorted(allrows, key=lambda r: r['url']):
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    if a.dead:
        write_json(S._DEAD, out / 'dead.json')
    n = len(rows) or 1
    summary = dict(
        date=today.isoformat(), sites=len(want), kept=len(keep), crawled=len(rows), not_reached=left,
        fetched=sum(r['fetch_ok'] for r in rows), dead=sum(r['dead'] for r in rows),
        blocked=sum(r['blocked'] for r in rows), social_or_marketplace=sum(bool(r['skipped']) and not r['dead'] for r in rows),
        name_on_page=sum(r['name_on_page'] for r in rows), hours=sum(bool(r['hours']) for r in rows),
        hours_jsonld=sum(r.get('hours_method') == 'json-ld' for r in rows),
        hours_conflict=sum(r['hours_conflict'] for r in rows), js_required=sum(r['js_required'] for r in rows),
        menu=sum(bool(r['menu']) for r in rows), socials=sum(bool(r['socials']) for r in rows),
        address_on_page=sum(bool(r.get('address_match')) for r in rows), closed_notice=sum(bool(r.get('closed_notice')) for r in rows),
        parked=sum(r.get('page_state') == 'parked' for r in rows), placeholder=sum(r.get('page_state') == 'placeholder' for r in rows),
    )
    summary['shares'] = {k: round(summary[k] / n, 3) for k in ('fetched', 'dead', 'blocked', 'hours', 'name_on_page', 'address_on_page')}
    write_json(summary, out / 'summary.json')
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main()
