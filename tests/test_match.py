from builder.match import Namer, decide, match


def rec(ref, name, lat=51.54, lon=0.71, brand=None, pc=None, addr=None, veto=False):
    return dict(ref=ref, name=name, brand=brand, lat=lat, lon=lon, pc=pc, addr=addr, veto=veto)


FILLER = [rec(f'f{i}', w) for i, w in enumerate(
    'fish bar pizza house chinese kitchen station cafe news hair beauty nails dental london road'.split() * 40)]


def namer(*extra):
    return Namer(FILLER + list(extra), locality=['southend', 'leigh-on-sea'])


def test_short_hyphen_names_glue():
    n = namer()
    assert n.compare('TA-KO', 'Tako')[0] == 'equal'
    assert n.compare('Ta Ko', 'TA-KO Tacos')[0] in ('equal', 'contained')


def test_locality_words_do_not_count():
    assert namer().compare('Papitos Southend', 'Papitos')[0] == 'equal'


def test_rules_need_distance_and_postcodes():
    n = namer()
    a, b = rec('a', 'Papitos'), rec('b', 'Papitos')
    assert decide(n, a, b, 120) == 'equal'
    assert decide(n, a, b, 600) is None
    assert decide(n, dict(a, pc='SS11AA'), dict(b, pc='SS99ZZ'), 120) is None
    assert decide(n, dict(a, pc='SS11AA'), dict(b, pc='SS11AA'), 350) == 'equal'


def test_schools_and_parks_are_never_targets():
    n = namer()
    assert decide(n, rec('a', 'Chalkwell Hall'), rec('b', 'Chalkwell Hall', veto=True), 10) is None


def test_chains_need_to_be_close():
    n = namer(rec('t', 'Tesco', brand='Tesco'))
    a, b = rec('a', 'Tesco Express'), rec('b', 'Tesco Express')
    assert decide(n, a, b, 60) == 'equal'
    assert decide(n, a, b, 120) is None


def test_one_to_one_keeps_the_nearest():
    n = namer()
    y = rec('y', 'Papitos')
    near, far = rec('x1', 'Papitos', lat=51.5401), rec('x2', 'Papitos', lat=51.5410)
    links = match(n, [far, near], [y])
    assert list(links) == ['x1']


def test_brand_links_need_the_same_kind_of_business():
    from builder.match import cand, decide
    coop_food = cand(dict(ref='f', name='The Co-operative Group', lat=51.5, lon=0.7, tags={'shop': 'supermarket'}))
    funeral = dict(cand(dict(ref='g', name='Great Wakering Funeralcare', lat=51.5, lon=0.7001,
                             tags={'shop': 'funeral_directors'})), brand='Co-op')
    shop = dict(cand(dict(ref='s', name='Wakering Co-op', lat=51.5, lon=0.7001, tags={'shop': 'convenience'})), brand='Co-op')
    namer = Namer([coop_food, funeral, shop, {'name': 'Co-op', 'brand': 'Co-op'}])
    assert decide(namer, coop_food, funeral, 9.5) is None
    assert decide(namer, coop_food, shop, 9.5) == 'brand-on-spot'


def test_far_candidates_come_from_the_postcode_and_address_indexes():
    """Beyond 150 m only a shared postcode or street address can link; match() finds those by index."""
    n = namer()
    x = rec('x', 'Papitos', pc='SS11AA', addr='5 high street')
    by_pc = rec('p', 'Papitos', lat=51.5430, pc='SS11AA')               # about 330 m north
    by_addr = rec('a', 'Papitos', lat=51.5430, lon=0.7101, addr='5 high street')
    neither = rec('n', 'Papitos', lat=51.5430, lon=0.7102)
    for y in (by_pc, by_addr):
        assert match(n, [x], [y, neither]) == {'x': ('equal', y, match(n, [x], [y])['x'][2])}
    assert match(n, [x], [neither]) == {}
