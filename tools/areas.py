"""Region files from ONS local authority boundaries (OGL; contains OS data) for Great Britain, and
from OpenStreetMap's administrative boundaries (ODbL) elsewhere. Runs on Actions only.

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


def overpass(q, timeout=240):
    """Overpass's answer from the first server that gives one (the builder's list, in order)."""
    from builder.sources.osm import OVERPASS
    errors = []
    for url in OVERPASS:
        try:
            return json.loads(http_get(url + '?' + urllib.parse.urlencode(dict(data=q)), timeout=timeout, tries=2))
        except Exception as err:
            errors.append(f'{url.split("/")[2]}: {err}')
    raise RuntimeError('; '.join(errors))


def osm_boundary(country, spec):
    """(relation id, name, shapely geometry) of one administrative area from Overpass, by
    {name, admin_level} or {wikidata} within the country."""
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union
    if 'wikidata' in spec:
        sel = f'rel(area.c)["boundary"="administrative"]["wikidata"="{spec["wikidata"]}"];'
    else:
        levels = spec['admin_level'] if isinstance(spec['admin_level'], list) else [spec['admin_level']]
        name = f'["name"~"{spec["name_re"]}"]' if 'name_re' in spec else f'["name"="{spec["name"]}"]'
        sel = f'rel(area.c)["boundary"="administrative"]["admin_level"~"^({"|".join(map(str, levels))})$"]{name};'
    q = f'[out:json][timeout:180];area["ISO3166-1"="{country}"]["admin_level"="2"]->.c;{sel}out geom;'
    doc = overpass(q)
    rels = [e for e in doc.get('elements', []) if e['type'] == 'relation']
    if len(rels) != 1:
        hint = ''
        if not rels:
            # What is there, to choose from: boundaries whose name holds the area's first word.
            word = (spec.get('label') or spec.get('name') or spec.get('name_re', '')).strip('^$').split()[0]
            q = (f'[out:json][timeout:120];area["ISO3166-1"="{country}"]["admin_level"="2"]->.c;'
                 f'rel(area.c)["boundary"]["name"~"{word}",i];out tags;')
            try:
                found = overpass(q, timeout=180)
                hint = '; candidates: ' + '; '.join(
                    f"r{e['id']} {t.get('name')!r} boundary={t.get('boundary')} admin_level={t.get('admin_level')} "
                    f"wikidata={t.get('wikidata')}" for e in found.get('elements', [])[:25] for t in [e.get('tags', {})])
            except Exception as err:
                hint = f'; candidates not listed: {err}'
        raise RuntimeError(f'OSM boundary {spec} in {country}: {len(rels)} relations '
                           f'{[(e["id"], e.get("tags", {}).get("name")) for e in rels]}{hint}')
    rel = rels[0]
    lines = {'outer': [], 'inner': []}
    for m in rel.get('members', []):
        if m['type'] == 'way' and m.get('geometry') and m.get('role', 'outer') in ('outer', 'inner', ''):
            lines['inner' if m.get('role') == 'inner' else 'outer'].append(
                LineString([(g['lon'], g['lat']) for g in m['geometry']]))
    outer = unary_union(list(polygonize(unary_union(lines['outer']))))
    inner = unary_union(list(polygonize(unary_union(lines['inner'])))) if lines['inner'] else None
    geom = (outer.difference(inner) if inner is not None else outer).buffer(0).simplify(0.0001, preserve_topology=True)
    if geom.is_empty:
        raise RuntimeError(f'OSM boundary {spec} in {country}: rings did not close')
    return rel['id'], rel.get('tags', {}).get('name'), geom


# Districts, not squares or landmarks ('locality' is often a square: Kauppatori).
PLACES = 'suburb|quarter|neighbourhood|borough|village|hamlet'
NAME_KEYS = ('name', 'name:fi', 'name:sv', 'name:nb', 'name:no', 'name:nn', 'name:fr', 'name:nl', 'name:en', 'name:ga',
             'alt_name', 'short_name')


def finnish_genitives(w):
    """Likely genitive forms of a folded Finnish place name, as names use them: 'Kontulan kirjasto',
    'Itäkeskuksen apteekki', 'Sörnäisten metroasema'. Wrong guesses are harmless extra words."""
    out = {w + 'n'}
    if w.endswith('nen'):
        out |= {w[:-3] + 'sen', w[:-3] + 'sten'}
    if w.endswith('s'):
        out |= {w[:-1] + 'ksen', w + 'en'}
    if w.endswith(('i', 'e')):
        out.add(w[:-1] + 'en')
    if w.endswith('ki'):
        out.add(w[:-2] + 'en')
    if w.endswith('ti'):
        out.add(w[:-2] + 'den')
    if w.endswith('nta'):
        out.add(w[:-3] + 'nnan')
    if w.endswith(('lto', 'lta')):
        out.add(w[:-3] + 'll' + w[-1] + 'n')
    return out


def district_words(elements, country):
    """Locality words from the districts inside an area: single-word names of 4+ letters (and their
    genitives in Finland). Without them 'St1 Lauttasaari' and 'CAP-Autokoulu Lauttasaari' share a
    rare word at one street address and read as one place (12 Dec)."""
    words = set()
    for e in elements:
        t = e.get('tags', {})
        for k in NAME_KEYS:
            for name in (t.get(k) or '').split(';'):
                f = fold(name)
                if ' ' in f or len(f) < 4 or not f.isalpha():
                    continue
                words.add(f)
                if country == 'FI':
                    words |= finnish_genitives(f)
    return words


def districts(rid, country):
    """District words for the boundary relation rid, from Overpass."""
    q = (f'[out:json][timeout:180];rel({rid});map_to_area->.a;'
         f'(nwr(area.a)["place"~"^({PLACES})$"]["name"];'
         f'rel(area.a)["boundary"="administrative"]["admin_level"~"^(9|10|11)$"]["name"];);out tags;')
    return district_words(overpass(q, timeout=240).get('elements', []), country)


def osm_areas(conf, out):
    """Region files for the osm_groups of areas.yaml (outside Great Britain)."""
    import time
    errors = []
    for g in conf.get('osm_groups', []):
        for a in g['areas']:
            try:
                rid, name, geom = osm_boundary(g['country'], a)
            except Exception as err:
                errors.append(f"{a['id']}: {err}")
                print(errors[-1], flush=True)
                continue
            finally:
                time.sleep(5)  # one Overpass query at a time, with room between them
            try:
                local = districts(rid, g['country'])
            except Exception as err:
                errors.append(f"{a['id']}: districts: {err}")
                print(errors[-1], flush=True)
                continue
            finally:
                time.sleep(5)
            old_path = out / f"{a['id']}.json"
            old = json.loads(old_path.read_text()) if old_path.exists() else {}
            w, s, e, n = geom.bounds
            region = dict(
                id=a['id'], name=a.get('label') or name, country=g['country'], tz=g['tz'], osm_relation=rid,
                bbox=[round(s, 5), round(w, 5), round(n, 5), round(e, 5)], area=f"areas/{a['id']}.geojson", halo_m=500,
                geofabrik=g['geofabrik'], overture_min_confidence=0.77,
                locality_words=sorted(set(g.get('locality_words', [])) | set(a.get('locality_words', []))
                                      | set(fold(a.get('label') or name).split()) - {'and', 'of', 'the'}),
            )
            region.update({k: old[k] for k in KEEP if k in old})
            # Words set by hand stay; the districts are added to them.
            region['locality_words'] = sorted(set(region['locality_words']) | local)
            (out / 'areas').mkdir(parents=True, exist_ok=True)
            (out / 'areas' / f"{a['id']}.geojson").write_text(json.dumps(dict(
                type='Feature', properties=dict(osm_relation=rid, name=name,
                                                source='OpenStreetMap administrative boundary, ODbL'),
                geometry=mapping(geom)), separators=(',', ':')) + '\n')
            (out / f"{a['id']}.json").write_text(json.dumps(region, indent=2, ensure_ascii=False) + '\n')
            print(f"{a['id']:28} r{rid}  {name}  {(out / 'areas' / (a['id'] + '.geojson')).stat().st_size // 1024} KB",
                  flush=True)
    return errors


def main(conf_path, out):
    actions_only()
    conf = yaml.safe_load(Path(conf_path).read_text())
    out = Path(out)
    errors = osm_areas(conf, out)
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
    if errors:
        raise SystemExit('OSM boundaries not found:\n' + '\n'.join(errors))


if __name__ == '__main__':
    main(*sys.argv[1:])
