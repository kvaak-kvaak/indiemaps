"""The website crawl: which sites it visits, what it keeps, and how the build uses it."""
from builder import assemble, evidence
from builder.crawl import run as crawl
from builder.sources import site

from tests.test_assemble import AS_OF, REGION, rows


def place(pid, url, sources=('osm',), status='open'):
    return dict(id=pid, name=pid, status=status, sources=list(sources),
                fields={'website': {'value': url}} if url else {})


def test_targets_skip_chains_closed_and_shared_hosts():
    ps = [place('a', 'https://moonfish.co.uk'), place('b', 'https://moonfish.co.uk'),
          place('t', 'https://www.tesco.com/store/1', sources=('atp', 'osm')),
          place('c', 'cafe-x.com', status='closed'),
          *[place(f'g{i}', f'https://www.greggs.co.uk/shop/{i}') for i in range(3)],
          place('n', None)]
    t = crawl.targets(ps)
    assert list(t) == ['https://moonfish.co.uk'] and t['https://moonfish.co.uk']['place_ids'] == ['a', 'b']


def test_compact_keeps_facts_not_copy():
    res = dict(fetch_ok=True, crawled_at='2026-12-06', pages=[{'status': 200}], name_on_page=True,
               hours_primary='Mo-Fr 09:00-17:00', jsonld=[], extras={'menu': [{'url': 'https://m.co/menu.pdf'}],
               'description': 'Our story...'}, socials={'instagram': 'https://instagram.com/m'})
    r = crawl.compact('https://m.co', dict(name='M', place_ids=['a']), res)
    assert r['hours'] == 'Mo-Fr 09:00-17:00' and r['menu'] == ['https://m.co/menu.pdf'] and not r['dead']
    assert 'description' not in str(r)
    dead = crawl.compact('https://gone.co', dict(name='G', place_ids=['b']),
                         dict(pages=[{'error': '[Errno -2] Name or service not known'}], crawled_at='2026-12-06'))
    assert dead['dead'] and not dead['fetch_ok']


def site_row(url, pid=None, **kw):
    r = dict(url=url, place_ids=[pid] if pid else [], fetch_ok=True, name_on_page=True, crawled_at='2026-12-06',
             hours='Mo-Su 08:00-16:00', menu=['https://moonfish.co.uk/menu'], socials={'instagram': 'https://instagram.com/moonfish'})
    r.update(kw)
    return site.normalize(r)


def test_site_rows_attach_fill_hours_and_count_as_evidence():
    r = rows()
    r['overture'][0]['website'] = 'https://www.moonfish.co.uk/'
    r['site'] = [site_row('https://moonfish.co.uk', None)]
    places, _, stats, _ = assemble.build(REGION, r, AS_OF, 0.77)
    p = next(p for p in places if 'site:https://moonfish.co.uk' in p['refs'])
    assert p['fields']['opening_hours']['source'] == 'site'
    assert p['position']['source'] != 'site'
    assert any(e['kind'] == 'website_live' for e in p['evidence'])
    assert {'kind': 'menu', 'url': 'https://moonfish.co.uk/menu'} not in p.get('socials', [])
    assert p['menu'] == ['https://moonfish.co.uk/menu'] and stats['site']['site-by-website'] == 1


def test_dead_or_unconfirmed_sites_give_no_hours():
    assert site_row('https://x.co', dead=True, fetch_ok=False)['opening_hours'] is None
    assert site_row('https://x.co', name_on_page=False)['opening_hours'] is None
    assert site_row('https://x.co', hours_conflict=True)['opening_hours'] is None
    dead = evidence.item(site_row('https://x.co', dead=True, fetch_ok=False), AS_OF)
    assert dead['kind'] == 'website_dead' and dead['weight'] == 0


def test_first_crawl_rows_with_hours_as_dicts_still_read():
    r = site_row('https://m.co', hours={'osm': 'Mo-Sa 09:00-18:00', 'method': 'json-ld', 'kind': 'dine-in'},
                 hours_alt={'osm': 'Mo-Sa 09:00-19:00', 'method': 'regex', 'kind': 'dine-in'})
    assert r['opening_hours'] == 'Mo-Sa 09:00-18:00' and r['extra']['hours_method'] == 'json-ld'
    res = dict(fetch_ok=True, crawled_at='2026-12-06', pages=[{'status': 200}], name_on_page=True,
               hours_primary={'osm': 'Tu-Su 12:00-22:00', 'method': 'regex', 'kind': 'dine-in'})
    c = crawl.compact('https://m.co', dict(name='M', place_ids=['a']), res)
    assert c['hours'] == 'Tu-Su 12:00-22:00' and c['hours_method'] == 'regex'
