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


def test_targets_read_the_street_from_a_one_line_address():
    def at(pid, address, city):
        return dict(id=pid, name=pid, status='open', sources=['overture'],
                    fields={'website': {'value': f'https://{pid}.no'}, 'address': {'value': address}, 'city': {'value': city}})
    ps = [at('a', 'Nydalsveien 36', 'Oslo'), at('b', '1030 Bruxelles', 'Bruxelles'), at('c', 'Rue De Brabant, 130', 'BRUXELLES'),
          at('d', 'Storgata 1', 'Oslo'), at('e', 'Thorvald Meyers gate 2', 'OSLO'), at('f', 'Rue Neuve 1', 'Bruxelles')]
    near = crawl.localities(ps)
    assert near == {'oslo', 'bruxelles'}
    t = crawl.targets(ps, near)
    assert (t['https://a.no']['street'], t['https://a.no']['housenumber']) == ('nydalsveien', '36')
    assert t['https://b.no']['street'] is None and t['https://b.no']['housenumber'] is None
    assert (t['https://c.no']['street'], t['https://c.no']['housenumber']) == ('rue de brabant', '130')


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


# Crawl v2 (6 Dec): a live site counts only when a page shows this premises' address.

from builder.crawl import sitehours as S
from builder.sources import atp
from tests.test_assemble import osm


def test_address_on_page_needs_this_premises_postcode_or_a_distinctive_street():
    assert S.address_on_page(['Visit us at 12 Hamlet Court Road, SS0 7EX'], '', 'SS0 7EX') == 'postcode'
    assert S.address_on_page(['Find us'], '{"postalCode":"SS0  7EX"}', 'SS0 7EX') == 'postcode'
    assert S.address_on_page(['12 Hamlet Court Road, Westcliff'], '', None, 'Hamlet Court Road') == 'street'
    assert S.address_on_page(['Stores on every High Street'], '', None, 'High Street') is None
    assert S.address_on_page(['wilko: shop online for homewares'], '', 'SS1 1AB', 'High Street') is None
    # One-word streets need this premises' number beside them.
    assert S.address_on_page(['Ravintola Nuri, Myllypurontie 1, Helsinki'], '', None, 'Myllypurontie', '1') == 'street'
    assert S.address_on_page(['Storgata 12 B, 0184 Oslo'], '', '0184', 'Storgata', '12 B') == 'street'
    assert S.address_on_page(['Myllypurontie 13'], '', None, 'Myllypurontie', '1') is None
    assert S.address_on_page(['Myllypurontie'], '', None, 'Myllypurontie', None) is None
    # Letters outside English stay whole (13 Dec).
    assert S.address_on_page(['Ruseløkkveien 14, Oslo'], '', None, 'ruseløkkveien', '14') == 'street'
    assert S.address_on_page(['Chaussée de Louvain 45'], '', None, 'Chaussee de Louvain', '45') == 'street'


def test_four_digit_postcodes_need_a_place_name_or_postal_data():
    near = frozenset({'oslo', 'bruxelles', 'schaerbeek', 'saint gilles'})
    assert S.address_on_page(['Besøk oss: 0484 OSLO'], '', '0484', localities=near) == 'postcode'
    assert S.address_on_page(['Rue de Brabant 130, B-1030 Schaerbeek'], '', '1030', localities=near) == 'postcode'
    assert S.address_on_page(['1060 Saint-Gilles'], '', '1060', localities=near) == 'postcode'
    assert S.address_on_page(['x'], '<span itemprop="postalCode">1030</span>', '1030') == 'postcode'
    assert S.address_on_page(['x'], '{"postalCode": "1030"}', '1030') == 'postcode'
    assert S.address_on_page(['Menu 1030 euros', 'Copyright 1030'], '', '1030', localities=near) is None
    assert S.address_on_page(['Tel 02 513 1030 Bruxelles'], '', '1030', localities=near) is None
    assert S.address_on_page(['0484 Oslo'], '', '0484') is None
    assert S.address_on_page(['10300 Bruxelles'], '', '1030', localities=near) is None


def test_closure_notices_are_permanent_ones_only():
    assert S.closed_notice(['After 30 years we have now closed. Thank you all.']) == 'we have now closed'
    assert S.closed_notice(['The company ceased trading in 2024.']) == 'ceased trading'
    assert S.closed_notice(['We have closed on Mondays until spring.']) is None
    assert S.closed_notice(['Due to COVID-19 we have closed temporarily.']) is None
    assert S.closed_notice(['We have now closed for the Christmas holidays.']) is None
    assert S.closed_notice(['Open daily 9-5. Closed Sundays.']) is None


def test_closure_notices_outside_britain():
    import unicodedata
    assert S.closed_notice(['Ravintola on suljettu pysyvästi. Kiitos!']) == 'suljettu pysyvästi'
    assert S.closed_notice(['Butiken är permanent stängd sedan mars.']) == 'permanent stängd'
    assert S.closed_notice(['Restauranten er permanent stengt.']) == 'permanent stengt'
    assert S.closed_notice([unicodedata.normalize('NFD', 'Le restaurant est définitivement fermé.')]) == 'définitivement fermé'
    assert S.closed_notice(['De winkel is definitief gesloten.']) == 'definitief gesloten'
    assert S.closed_notice(['Ma-pe 10-18, la 10-15. Sunnuntaisin suljettu.']) is None
    assert S.closed_notice(['Ravintola on suljettu pysyvästi? Ei, vain tilapäisesti remontin ajan.']) is None
    assert S.closed_notice(['Lördag: stängt']) is None


def test_parked_and_placeholder_pages():
    assert S.page_state('This domain may be for sale. Buy this domain today!', '') == 'parked'
    assert S.page_state('Coming soon', '<html>') == 'placeholder'
    assert S.page_state('Coming soon: our new winter menu. ' + 'Fresh food daily. ' * 60, '') is None


def test_v2_site_counts_only_with_the_address_on_the_page():
    national = site_row('https://www.wilko.com/', v=2, address_match=None)
    local = site_row('https://moonfish.co.uk', v=2, address_match='postcode')
    closed = site_row('https://moonfish.co.uk', v=2, address_match='postcode', closed_notice='we have now closed')
    parked = site_row('https://moonfish.co.uk', v=2, page_state='parked')
    assert evidence.item(national, AS_OF) is None
    assert evidence.item(local, AS_OF)['kind'] == 'website_live'
    assert evidence.item(closed, AS_OF)['kind'] == 'website_says_closed' and closed['opening_hours'] is None
    assert evidence.item(parked, AS_OF)['kind'] == 'website_dead'
    first_crawl = site_row('https://moonfish.co.uk')
    assert evidence.item(first_crawl, AS_OF)['kind'] == 'website_live'


def test_a_closure_notice_keeps_a_place_off_the_map():
    r = rows()
    r['osm'].append(osm('osm:n88', 'Gull Cafe', 51.57, 0.66, amenity='cafe', website='https://gullcafe.co.uk'))
    r['site'] = [site_row('https://gullcafe.co.uk', 'osm:n88', v=2, address_match='postcode', closed_notice='we have closed')]
    places, *_ = assemble.build(REGION, r, AS_OF, 0.77)
    p = next(p for p in places if p['id'] == 'osm:n88')
    assert p['status'] == 'unknown' and any(e['kind'] == 'website_says_closed' for e in p['evidence'])


def test_brand_hosts_are_one_chain_sites_not_booking_platforms():
    nat = [dict(website=f'https://www.frankieandbennys.com/restaurants/{i}', brand="Frankie & Benny's", name='x') for i in range(6)]
    nat += [dict(website=f'https://www.fresha.com/a/salon-{i}', brand=None, name=f'Salon {i}') for i in range(9)]
    hosts = atp.brand_hosts(nat, nat[:1])
    assert set(hosts) == {'frankieandbennys.com'} and hosts['frankieandbennys.com']['here'] == 1
    assert atp.host_candidates('https://restaurants.frankieandbennys.com/x') == ['restaurants.frankieandbennys.com', 'frankieandbennys.com']
    assert atp.host_candidates('http://gullcafe.co.uk') == ['gullcafe.co.uk']


def test_a_chain_listing_the_brand_does_not_list_here_is_search_only():
    r = rows()
    from tests.test_assemble import ovt
    r['overture'].append(ovt('ovt:fb', "Frankie & Benny's", 51.57, 0.66, 0.95, 'italian_restaurant'))
    r['overture'][-1]['website'] = 'https://www.frankieandbennys.com/restaurants/'
    r['osm'].append(osm('osm:n99', 'New Look', 51.575, 0.67, shop='clothes'))
    r['osm'][-1]['website'] = 'https://www.newlook.com/uk'
    r['osm'][-1]['source_date'] = '2026-11-01'  # touched recently, so OSM alone pins it
    r['site'] = [site_row('https://www.frankieandbennys.com/restaurants/', 'ovt:fb')]
    hosts = {'frankieandbennys.com': dict(brand="Frankie & Benny's", national=120, here=0),
             'newlook.com': dict(brand='New Look', national=19, here=0)}
    places, _, stats, _ = assemble.build(REGION, r, AS_OF, 0.77, brand_hosts=hosts)
    by_id = {p['id']: p for p in places}
    assert by_id['ovt:fb']['status'] == 'unknown' and any(e['kind'] == 'brand_unlisted' for e in by_id['ovt:fb']['evidence'])
    assert by_id['osm:n99']['status'] == 'open'  # mapped in OSM: a partial brand list doesn't override it
    assert stats['brand_unlisted'] == dict(hosts=2, places=1)
    places, *_ = assemble.build(REGION, r, AS_OF, 0.77)
    assert next(p for p in places if p['id'] == 'ovt:fb')['status'] == 'open'


def test_crawl_plan_takes_a_third_never_reached_first_and_leaves_refusals_alone():
    import datetime
    today = datetime.date(2027, 2, 1)
    want = {f'https://s{i}.co': dict(name=f'S{i}', place_ids=[f'p{i}'], postcode=None) for i in range(9)}
    v = crawl.VERSION
    prev = {
        'https://s1.co': dict(url='https://s1.co', v=v, fetch_ok=True, crawled_at='2026-12-07'),
        'https://s2.co': dict(url='https://s2.co', v=v, fetch_ok=True, crawled_at='2026-11-01'),
        'https://s3.co': dict(url='https://s3.co', v=v, fetch_ok=False, blocked=True, crawled_at='2026-12-07'),
        'https://s4.co': dict(url='https://s4.co', v=v, fetch_ok=False, crawled_at='2026-12-07'),
        'https://s5.co': dict(url='https://s5.co', v=v, fetch_ok=True, crawled_at='2027-01-20'),
        'https://s6.co': dict(url='https://s6.co', v=v, fetch_ok=True, crawled_at='2026-10-01'),
        'https://s7.co': dict(url='https://s7.co', v=v, fetch_ok=True, crawled_at='2026-10-15'),
        'https://s8.co': dict(url='https://s8.co', v=v, fetch_ok=False, blocked=True, crawled_at='2026-10-01'),
    }
    todo, held, recent = crawl.plan(want, prev, today, .34)
    # 9 sites, a third rounded up: never reached (s0), failed oldest first (s8, whose hold is over; s4),
    # then the oldest checked.
    assert [u for u, _ in todo] == ['https://s0.co', 'https://s8.co', 'https://s4.co', 'https://s6.co']
    assert held == ['https://s3.co'] and recent == ['https://s5.co']


def test_brake_stops_an_area_that_refuses_us():
    b = crawl.Brake()
    for i in range(60):
        b.note(dict(skipped=None, blocked=i % 4 == 0))
    assert not b.stopped
    for _ in range(20):
        b.note(dict(skipped=None, blocked=True))
    assert b.stopped
