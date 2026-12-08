"""Check the named cases in tests/specimens.yaml against built places."""
from pathlib import Path

import yaml

from builder.common import fold

FILE = Path(__file__).resolve().parent.parent / 'tests' / 'specimens.yaml'


def load(region):
    return yaml.safe_load(FILE.read_text()).get(region, [])


def select(places, sel):
    if 'ref' in sel:
        return [p for p in places if sel['ref'] in p['refs']]
    name, addr = fold(sel['name']), fold(str(sel.get('address', '')))
    out = []
    for p in places:
        names = [fold(p.get('name') or '')] + [fold(link_name) for link_name in p.get('member_names', [])]
        if not any(name in n for n in names):
            continue
        if addr:
            texts = [fold(str((f or {}).get('value', ''))) for k, f in p['fields'].items() if k in ('address', 'housenumber')]
            texts += [fold(a) for a in p.get('member_addresses', [])]
            if not any(addr in t for t in texts):
                continue
        out.append(p)
    return out


def check(case, places, names=None):
    if 'pending' in case:
        return 'pending', case['pending']
    if 'separate' in case:
        a, b = (select(places, s) for s in case['separate'])
        if not a or not b:
            return 'not_found', f'found {len(a)} and {len(b)}'
        shared = {p['id'] for p in a} & {p['id'] for p in b}
        return ('fail', f'merged into {sorted(shared)}') if shared else ('pass', f'{len(a)} and {len(b)} places')
    if 'single' in case:
        found = select(places, case['single'])
        return ('pass' if len(found) == 1 else 'not_found' if not found else 'fail'), f'{len(found)} places'
    if 'not_open' in case:
        found = select(places, case['not_open'])
        bad = [p['id'] for p in found if p['status'] == 'open']
        return ('fail', f'open: {bad}') if bad else ('pass', f'{len(found)} places, none open')
    if 'linked' in case:
        a, b = (select(places, s) for s in case['linked'])
        if not a or not b:
            return 'not_found', f'found {len(a)} and {len(b)}'
        return ('pass', a[0]['id']) if {p['id'] for p in a} & {p['id'] for p in b} else ('fail', 'not linked')
    if 'not_linked' in case:
        a, b = (select(places, s) for s in case['not_linked'])
        shared = {p['id'] for p in a} & {p['id'] for p in b}
        return ('fail', f'linked in {sorted(shared)}') if shared else ('pass', f'{len(a)} and {len(b)} places')
    if 'distinct' in case:
        found = select(places, case['distinct'])
        src = case['distinct']['source']
        multi = [p['id'] for p in found if sum(r.startswith(src + ':') for r in p['refs']) > 1]
        if not found:
            return 'not_found', '0 places'
        return ('fail', f'merged: {multi}') if multi else ('pass', f'{len(found)} places')
    if 'pin_source' in case:
        found = select(places, case['pin_source']['select'])
        if not found:
            return 'not_found', '0 places'
        bad = [p['id'] for p in found if p['position']['source'] != case['pin_source']['source']]
        return ('fail', f'pinned from another source: {bad}') if bad else ('pass', f'{len(found)} places')
    if 'card' in case:
        # What the place's card shows: pinned if asked, and each listed field (menu and socials are
        # the crawler's lists; the rest are fields).
        c = case['card']
        found = select(places, c['select'])
        if not found:
            return 'not_found', '0 places'
        p = found[0]
        missing = [k for k in c.get('has', [])
                   if not (p.get(k) if k in ('menu', 'socials') else (p['fields'].get(k) or {}).get('value'))]
        if c.get('pinned') and p['status'] != 'open':
            missing.insert(0, f"pin (status {p['status']})")
        return ('fail', f'missing {missing}') if missing else ('pass', f"{p['name']}: {', '.join(c.get('has', []))}")
    if 'search' in case:
        # What the app's search finds: every word of the query starts a word of the place's search words.
        from builder import package
        want = fold(case['search']['finds'])
        records = [package.details(p) for p in places if p['in_region'] and package.browse(p)]
        index = [(r['name'], package.search_words(r).split()) for r in records]
        missed = []
        for q in case['search']['queries']:
            terms = fold(q).split()
            hits = [n for n, words in index if all(any(w.startswith(t) for w in words) for t in terms)]
            if not any(want in fold(n) for n in hits):
                missed.append(q)
        if not any(want in fold(n) for n, _ in index):
            return 'not_found', f'no searchable place named {want!r}'
        return ('fail', f'not found by {missed}') if missed else ('pass', f"found by all {len(case['search']['queries'])} queries")
    if 'name_search' in case:
        # Streets, places and postcodes, searched the way the apps search venues: every word of the query
        # starts a word of the name's search words. A GB area without names failed to get them.
        from builder import package
        c = case['name_search']
        if names is None:
            return 'not_found', 'these inputs were saved before names were fetched'
        if not names:
            return 'fail', 'no streets, places or postcodes in this area'
        want = fold(c['finds'])
        index = [(n, package.name_words(n).split()) for n in names if not c.get('kind') or n['kind'] == c['kind']]
        if not any(fold(n['name']) == want for n, _ in index):
            return 'fail', f"no {c.get('kind', 'name')} {c['finds']!r} in this area"
        missed = [q for q in c['queries'] if not any(fold(n['name']) == want for n, words in index
                                                     if all(any(w.startswith(t) for w in words) for t in fold(q).split()))]
        return ('fail', f'not found by {missed}') if missed else ('pass', f"{c['finds']}: found by all {len(c['queries'])} queries")
    return 'fail', 'unknown check'


def run(region, places, names=None):
    return [dict(id=c['id'], why=c['why'], status=s, detail=d) for c in load(region) for s, d in [check(c, places, names)]]
