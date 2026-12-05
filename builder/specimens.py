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


def check(case, places):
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
    return 'fail', 'unknown check'


def run(region, places):
    return [dict(id=c['id'], why=c['why'], status=s, detail=d) for c in load(region) for s, d in [check(c, places)]]
