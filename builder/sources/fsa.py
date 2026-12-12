"""Food Standards Agency hygiene register (OGL-3.0). Evidence only: never creates or moves a pin."""
import json
from pathlib import Path

from builder import categories as C
from builder.common import actions_only, fold, http_get, postcode, row, write_rows

LICENCE = 'OGL-UK-3.0'
API = {'x-api-version': '2', 'Accept': 'application/json'}


def establishments(doc):
    coll = doc['FHRSEstablishment']['EstablishmentCollection']
    if isinstance(coll, dict):
        coll = coll.get('EstablishmentDetail') or []
    return coll if isinstance(coll, list) else [coll]


def coord(v):
    try:
        f = float(v)
        return f if f else None
    except (TypeError, ValueError):
        return None


def normalize(e):
    btype = e.get('BusinessType') or ''
    geo = e.get('Geocode') or {}
    lines = [e.get(f'AddressLine{i}') for i in range(1, 5)]
    pc = e.get('PostCode')
    return row(
        ref=f"fsa:{e['FHRSID']}", source='fsa', name=e.get('BusinessName'),
        lat=coord(geo.get('Latitude')), lon=coord(geo.get('Longitude')), precision='postcode',
        postcode=pc, address=', '.join(x for x in lines if x) or None, city=lines[-1] if lines[-1] else None,
        source_date=(e.get('RatingDate') or '')[:10] or None, tags=dict(C.FSA_TYPES.get(btype, {})),
        extra={k: v for k, v in dict(business_type=btype, rating=e.get('RatingValue'),
                                     authority=e.get('LocalAuthorityName'), scheme=e.get('SchemeType'),
                                     in_scope=btype not in C.FSA_OUT_OF_SCOPE,
                                     postcode_key=postcode(pc)).items() if v not in (None, '')},
    )


def fetch(region, cache, out):
    if region['country'] != 'GB':
        return dict(source='fsa', rows=0, note='Great Britain only')
    actions_only()
    wanted = {fold(n) for n in region['fsa_authorities']}
    auths = json.loads(http_get('https://api.ratings.food.gov.uk/Authorities', headers=API))['authorities']
    rows, got = [], []
    for a in auths:
        if fold(a['Name']) not in wanted:
            continue
        url = a['FileName'].replace('http://', 'https://').rsplit('.', 1)[0] + '.json'
        doc = json.loads(http_get(url))
        items = establishments(doc)
        rows += [normalize(e) for e in items]
        got.append(dict(id=a['LocalAuthorityId'], name=a['Name'], rows=len(items),
                        extract_date=doc['FHRSEstablishment'].get('Header', {}).get('ExtractDate')))
    missing = wanted - {fold(g['name']) for g in got}
    if missing:
        raise RuntimeError(f'FSA authorities not found: {sorted(missing)}')
    write_rows(rows, Path(out) / 'fsa.parquet')
    return dict(source='fsa', licence=LICENCE, rows=len(rows), authorities=got,
                date=max((g['extract_date'] or '')[:10] for g in got) or None)
