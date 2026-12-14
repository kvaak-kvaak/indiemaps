"""Crawl venues' own websites for hours, menu links, socials and liveness. Actions only (D1).

    python -m builder.crawl.run --places places.jsonl.gz --previous site.jsonl.gz \
        --dead dead.json --out out/crawl [--share 0.34] [--limit N]

Targets are in-region places with a website that aren't chains (no AllThePlaces
member, and a host shared by fewer than CHAIN_HOSTS places), one visit per URL.
Gently (D20): each run crawls about a third of an area's sites, never-reached
first, then failed, then the oldest, so every site is checked about every 90
days. A site that refused us is left alone for HOLD_DAYS, one checked in the
last MIN_AGE days is not checked again, and an area stops for the run when
more than STOP_SHARE of its recent sites refuse us. Every site not crawled
keeps its last result. Output keeps facts only: hours strings, links and
status, never page copy (OG README, trust model).
"""
import argparse
import collections
import concurrent.futures
import datetime
import gzip
import json
import math
import threading
import time
import urllib.parse
from pathlib import Path

from builder import categories as C
from builder.common import actions_only, fold, street_and_number, write_json
from builder.crawl import sitehours as S

CHAIN_HOSTS = 3
BLOCKED = {401, 403, 429, 503}
HOLD_DAYS = 90     # a site that refused us is left alone this long
MIN_AGE = 30       # a site checked this recently is not checked again
STOP_SHARE = .30   # an area stops when this share of its recent sites refuse us (Southend's usual: .19)
STOP_WINDOW = 100  # ...out of the last this many it reached (counted from STOP_MIN on)
STOP_MIN = 50
VERSION = 2  # 2: address on page, closure notices, parked domains (6 Dec). Older rows are crawled again.


def host(url):
    h = urllib.parse.urlsplit(url).hostname or ''
    return h[4:] if h.startswith('www.') else h


def localities(places):
    """The area's place names, folded: city values on at least 3 places ('oslo', 'ixelles', 'brussel')."""
    n = collections.Counter(fold((p['fields'].get('city') or {}).get('value')) for p in places)
    return frozenset(c for c, k in n.items() if k >= 3 and len(c) >= 3 and not any(ch.isdigit() for ch in c))


def targets(places, near=frozenset()):
    """{url: {name, postcode, street, housenumber, place_ids}} for independents with an own website.
    Without a street, the street and number come from the one-line address (13 Dec), unless the
    'street' is one of the area's place names ('1030 Bruxelles')."""
    by_host = collections.Counter()
    picked = {}
    for p in places:
        f = p['fields']
        site = (f.get('website') or {}).get('value')
        if not site or p.get('status') == 'closed' or 'atp' in p['sources'] or 'chain' in p['sources'] \
                or C.search_only(p.get('tags')):
            continue
        if not site.startswith(('http://', 'https://')):
            site = 'https://' + site
        by_host[host(site)] += 1
        street, number = ((f.get('street') or {}).get('value'), (f.get('housenumber') or {}).get('value'))
        if not street:
            street, number = street_and_number((f.get('address') or {}).get('value'))
            if street in near:
                street = number = None
        t = picked.setdefault(site, dict(name=p['name'], postcode=(f.get('postcode') or {}).get('value'),
                                         street=street, housenumber=number, place_ids=[]))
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


def age(r, today):
    try:
        return (today - datetime.date.fromisoformat(r['crawled_at'])).days
    except (KeyError, TypeError, ValueError):
        return None


def plan(want, prev, today, share):
    """(todo, held, recent): this run's sites in order, those left alone after refusing us, and
    those checked too recently. Never reached first, then failed or crawled by an older version,
    then the oldest; at most `share` of the area's sites."""
    held, recent, cands = [], [], []
    for url, t in want.items():
        r = prev.get(url)
        a = age(r, today) if r else None
        if r and r.get('blocked') and a is not None and a < HOLD_DAYS:
            held.append(url)
        elif r and r.get('fetch_ok') and r.get('v') == VERSION and a is not None and a < MIN_AGE:
            recent.append(url)
        else:
            rank = 0 if not r else 1 if not r.get('fetch_ok') or r.get('v') != VERSION else 2
            cands.append(((rank, (r.get('crawled_at') or '') if r else ''), url, t))
    cands.sort(key=lambda c: c[0])
    quota = math.ceil(len(want) * share)
    return [(u, t) for _, u, t in cands[:quota]], held, recent


class Brake:
    """Stops an area's run when too many of its recent sites refuse us (D20)."""

    def __init__(self):
        self.recent = collections.deque(maxlen=STOP_WINDOW)
        self.lock = threading.Lock()
        self.stopped = False

    def note(self, row):
        if row['skipped']:
            return
        with self.lock:
            self.recent.append(bool(row['blocked']))
            if len(self.recent) >= STOP_MIN and sum(self.recent) > STOP_SHARE * len(self.recent):
                if not self.stopped:
                    print(f'Stopping: {sum(self.recent)} of the last {len(self.recent)} sites refused us', flush=True)
                self.stopped = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--places', required=True)
    ap.add_argument('--previous', default='')
    ap.add_argument('--dead', default='')
    ap.add_argument('--out', required=True)
    ap.add_argument('--share', type=float, default=.34, help="the area's share of sites crawled this run")
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--budget-min', type=float, default=60, help='stop starting new sites after this many minutes')
    a = ap.parse_args()
    actions_only()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    places = read_jsonl(a.places)
    near = localities(places)
    want = targets(places, near)
    today = datetime.date.today()
    prev = {r['url']: upgrade(r) for r in read_jsonl(a.previous)} if a.previous else {}
    todo, held, recent = plan(want, prev, today, a.share)
    if a.limit:
        todo = todo[:a.limit]
    if a.dead:
        try:
            S._DEAD = json.loads(Path(a.dead).read_text())
        except (OSError, ValueError):
            S._DEAD = {}
    print(f'{len(want)} sites: {len(todo)} to crawl, {len(held)} left alone after refusing us, '
          f'{len(recent)} checked in the last {MIN_AGE} days', flush=True)
    start, rows, brake = time.time(), [], Brake()
    stopped = None

    def one(item):
        nonlocal stopped
        url, t = item
        if brake.stopped:
            stopped = 'refusals'
            return None
        if time.time() - start > a.budget_min * 60:
            stopped = stopped or 'time'
            return None
        r = compact(url, t, S.process(dict(name=t['name'], website=url, postcode=t['postcode'], street=t.get('street'),
                                              housenumber=t.get('housenumber'), localities=near)))
        brake.note(r)
        return r

    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as ex:
        for i, r in enumerate(ex.map(one, todo), 1):
            if r:
                rows.append(r)
            if i % 100 == 0:
                print(f'{i}/{len(todo)}', flush=True)
    if brake.stopped:
        stopped = 'refusals'
    left = len(todo) - len(rows)
    # Every wanted site keeps its last result unless crawled now.
    new = {r['url']: r for r in rows}
    allrows = [new.get(u) or dict(prev[u], place_ids=t['place_ids'], name=t['name'])
               for u, t in want.items() if u in new or u in prev]
    with gzip.open(out / 'site.jsonl.gz', 'wt') as f:
        for r in sorted(allrows, key=lambda r: r['url']):
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    if a.dead:
        write_json(S._DEAD, out / 'dead.json')
    n = len(rows) or 1
    summary = dict(
        date=today.isoformat(), sites=len(want), kept=len(allrows) - len(rows), crawled=len(rows), not_reached=left,
        never_reached=sum(u not in prev and u not in new for u in want), held_after_refusal=len(held),
        stopped=stopped,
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
