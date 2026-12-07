"""Region files from ONS local authority boundaries (OGL; contains OS data). Runs on Actions only.

    python tools/areas.py regions/areas.yaml regions/

Writes regions/<id>.json and regions/areas/<id>.geojson for every authority in areas.yaml:
- bbox: the boundary's extent; a place belongs to the area whose boundary holds its pin;
- fsa_authorities: the area's own FSA authority, then neighbours within the halo (for matching);
- geofabrik: the group's extracts.
Fields already set by hand in an existing region file are kept.
"""
import json
import re
import sys
import urllib.parse
from pathlib import Path

import yaml
from shapely.geometry import mapping, shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from builder.common import actions_only, fold, http_get  # noqa: E402

FSA = 'https://api.ratings.food.gov.uk/Authorities'
HALO_DEG = 0.006   # about 500 m, enough to find neighbours for the halo
KEEP = ('locality_words', 'overture_min_confidence', 'halo_m', 'name')


def slug(name):
    return re.sub(r'[^a-z0-9]+', '-', fold(name)).strip('-')


def key(name):
    """Authority names compared across ONS and FSA: 'Kingston upon Thames' = 'Kingston-Upon-Thames'."""
    s = fold(name.replace('-', ' '))
    s = re.sub(r'\b(london borough of|royal borough of|city of|borough|council|corporation|district)\b', ' ', s)
    return ''.join(s.split())


def boundaries(url, codes):
    where = ' OR '.join(f"LAD24CD LIKE '{c}'" if '%' in c else f"LAD24CD = '{c}'" for c in codes)
    q = urllib.parse.urlencode(dict(where=where, outFields='LAD24CD,LAD24NM', outSR=4326, f='geojson',
                                    maxAllowableOffset=0.0001, geometryPrecision=6, returnGeometry='true'))
    doc = json.loads(http_get(f'{url}/query?{q}'))
    if doc.get('error') or not doc.get('features'):
        raise RuntimeError(f'ONS boundaries: {doc.get("error") or "no features"} for {codes}')
    return doc['features']


def main(conf_path, out):
    actions_only()
    conf = yaml.safe_load(Path(conf_path).read_text())
    out = Path(out)
    fsa = {key(a['Name']): a['Name'] for a in json.loads(http_get(FSA, headers={'x-api-version': '2'}))['authorities']}
    areas = []
    for g in conf['groups']:
        codes = [g['codes']] if isinstance(g['codes'], str) else g['codes']
        for f in boundaries(conf['boundaries'], codes):
            code, name = f['properties']['LAD24CD'], f['properties']['LAD24NM']
            areas.append(dict(code=code, name=name, group=g, geom=shape(f['geometry']).buffer(0)))
    missing = [a['name'] for a in areas if key(a['name']) not in fsa]
    if missing:
        raise RuntimeError(f'No FSA authority for {missing}')
    for a in areas:
        a['id'] = conf.get('ids', {}).get(a['code']) or slug(a['name'])
    for a in areas:
        near = [b for b in areas if b is not a and b['geom'].intersects(a['geom'].buffer(HALO_DEG))]
        old_path = out / f"{a['id']}.json"
        old = json.loads(old_path.read_text()) if old_path.exists() else {}
        w, s, e, n = a['geom'].bounds
        region = dict(
            id=a['id'], name=a['name'], country='GB', tz='Europe/London', ons_code=a['code'],
            bbox=[round(s, 5), round(w, 5), round(n, 5), round(e, 5)], area=f"areas/{a['id']}.geojson", halo_m=500,
            geofabrik=a['group']['geofabrik'],
            fsa_authorities=[fsa[key(a['name'])]] + sorted(fsa[key(b['name'])] for b in near),
            overture_min_confidence=0.77,
            locality_words=sorted(set(a['group'].get('locality_words', [])) | set(fold(a['name']).split()) - {'and', 'of', 'the'}),
        )
        region.update({k: old[k] for k in KEEP if k in old})
        (out / 'areas').mkdir(parents=True, exist_ok=True)
        (out / 'areas' / f"{a['id']}.geojson").write_text(json.dumps(dict(
            type='Feature', properties=dict(code=a['code'], name=a['name'],
                                            source='ONS LAD Dec 2024 BFE, OGL; contains OS data'),
            geometry=mapping(a['geom'])), separators=(',', ':')) + '\n')
        (out / f"{a['id']}.json").write_text(json.dumps(region, indent=2, ensure_ascii=False) + '\n')
        print(f"{a['id']:28} {a['code']}  {len(region['fsa_authorities'])} FSA  "
              f"{(out / 'areas' / (a['id'] + '.geojson')).stat().st_size // 1024} KB")
    print(len(areas), 'areas')


if __name__ == '__main__':
    main(*sys.argv[1:])
