"""Venues' own websites, from the crawl job's release (`crawl-<region>`). Facts only.

Rows carry no position, so they never pin a place. They attach to the place the
crawl was made for (by id, else by website) and give hours, liveness, menu links
and socials. A missing crawl is a note, not a failure: the crawl runs on its own.
"""
import gzip
import json
from pathlib import Path

from builder.common import actions_only, http_get, row, write_rows
from builder.crawl.run import upgrade

LICENCE = 'facts from first-party websites (hours, links)'
BASE = 'https://github.com/kvaak-kvaak/indiemaps/releases/download/crawl-{region}/site.jsonl.gz'


def normalize(r):
    r = upgrade(dict(r))
    usable = r.get('fetch_ok') and (r.get('address_match') or r.get('name_on_page') or r.get('identity_match')) \
        and not r.get('closed_notice') and not r.get('page_state')
    return row(ref='site:' + r['url'], source='site', name=r.get('name'), lat=None, lon=None, precision=None,
               opening_hours=r.get('hours') if usable and not r.get('hours_conflict') else None,
               source_date=r.get('crawled_at'),
               extra={k: r.get(k) for k in ('v', 'url', 'place_ids', 'fetch_ok', 'dead', 'blocked', 'skipped', 'name_on_page',
                                             'hours_method', 'identity_match', 'hours_conflict', 'js_required', 'menu', 'socials',
                                             'address_match', 'closed_notice', 'page_state')})


def fetch(region, cache, out):
    actions_only()
    try:
        raw = http_get(BASE.format(region=region['id']), tries=2)
    except Exception as e:
        write_rows([], Path(out) / 'site.parquet')
        return dict(source='site', licence=LICENCE, rows=0, note=f'no crawl yet ({type(e).__name__})')
    rows = [normalize(json.loads(line)) for line in gzip.decompress(raw).decode().splitlines() if line.strip()]
    write_rows(rows, Path(out) / 'site.parquet')
    dates = sorted(r['source_date'] for r in rows if r['source_date'])
    return dict(source='site', licence=LICENCE, rows=len(rows), date=dates[-1] if dates else None,
                oldest=dates[0] if dates else None)
