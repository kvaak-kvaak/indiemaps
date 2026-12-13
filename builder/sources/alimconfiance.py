"""Alim'confiance (France's official food-safety inspections, Licence Ouverte, keyless): the food register's role.

The national dataset (dgal.opendatasoft.com, export_alimconfiance) holds about 70,000 inspections of
the last year, extracted daily, each with the place's name, address and a position geocoded from the
address. Like the British food register it confirms places and never places one itself, apart from
confirming a low-confidence Overture listing on the same spot (assemble.py, D24).
Canteens, slaughterhouses and approved processing plants are not places people visit and stay out.
A row with a closure date (date_de_cessation_bdnu) confirms nothing.
"""
import json
import re
import urllib.parse
from pathlib import Path

from builder.common import actions_only, fold, grow, http_get, row, write_rows

LICENCE = 'Licence-Ouverte-2.0'
ATTRIBUTION = "Alim'confiance, Ministère de l'Agriculture (Licence Ouverte)"
EXPORT = 'https://dgal.opendatasoft.com/api/explore/v2.1/catalog/datasets/export_alimconfiance/exports/json'
FIELDS = ('app_libelle_etablissement', 'enseigne', 'siret', 'adresse_2_ua', 'code_postal', 'libelle_commune', 'date_inspection',
          'geores', 'synthese_eval_sanit', 'app_libelle_activite_etablissement', 'agrement', 'date_de_cessation_bdnu',
          'numero_inspection', 'code_ua')
NOT_VENUES = re.compile(r'restauration collective|abattoir|entrepos|stockage|transformation|decoupe|collecte|producteur'
                        r'|centre de conditionnement|cuisine centrale')
# Activity words -> OSM tags; the first that fits wins.
KINDS = ((r'restauration rapide|snack|sandwich', {'amenity': 'fast_food'}), (r'restaurant', {'amenity': 'restaurant'}),
         (r'debit de boissons|\bbar\b|cafe', {'amenity': 'bar'}), (r'boulang|patiss', {'shop': 'bakery'}),
         (r'boucher|charcut|volaill', {'shop': 'butcher'}), (r'poisson', {'shop': 'seafood'}), (r'fromag', {'shop': 'cheese'}),
         (r'traiteur', {'shop': 'deli'}), (r'glac', {'amenity': 'ice_cream'}), (r'chocolat|confiser', {'shop': 'confectionery'}),
         (r'supermarche|hypermarche|libre service', {'shop': 'supermarket'}),
         (r'alimentation generale|epicerie|superette|primeur', {'shop': 'convenience'}))


def activity(r):
    a = r.get('app_libelle_activite_etablissement')
    return fold(' '.join(a) if isinstance(a, list) else str(a or ''))


def tags_for(text):
    for pat, tags in KINDS:
        if re.search(pat, text):
            return dict(tags)
    return {}


def normalize(r):
    """One inspection as a row, or (None, why)."""
    name = ' '.join(str(r.get('app_libelle_etablissement') or r.get('enseigne') or '').split())
    geo = r.get('geores') or {}
    if not name or geo.get('lat') is None:
        return None, 'no name or position'
    act = activity(r)
    if r.get('agrement') or NOT_VENUES.search(act):
        return None, 'not a venue'
    if r.get('date_de_cessation_bdnu'):
        return None, 'ceased'
    tags = tags_for(act)
    tags['name'] = name
    ref = r.get('code_ua') or r.get('siret') or r.get('numero_inspection')
    return row(ref=f'alim:{ref}', source='alimconfiance', name=name, lat=float(geo['lat']), lon=float(geo['lon']),
               precision='aggregator', postcode=str(r.get('code_postal') or '') or None,
               city=' '.join(str(r.get('libelle_commune') or '').split()) or None,
               address=' '.join(str(r.get('adresse_2_ua') or '').split()) or None,
               source_date=(r.get('date_inspection') or '')[:10] or None, tags=tags,
               extra={k: v for k, v in dict(siret=r.get('siret'), result=r.get('synthese_eval_sanit'), activity=act,
                                            enseigne=r.get('enseigne')).items() if v}), None


def export_url(box):
    """The area's inspections only: south, west, north, east."""
    s, w, n, e = box
    q = dict(select=','.join(FIELDS), where=f'in_bbox(geores, {s}, {w}, {n}, {e})')
    return EXPORT + '?' + urllib.parse.urlencode(q)


def fetch(region, cache, out):
    if region.get('country') != 'FR':
        return dict(source='alimconfiance', rows=0, note='France only')
    actions_only()
    box = grow(region['bbox'], region['halo_m'])
    raw = json.loads(http_get(export_url(box)))
    rows, why = {}, {}
    for r in raw:
        x, reason = normalize(r)
        if x is None:
            why[reason] = why.get(reason, 0) + 1
            continue
        # One row per establishment: its newest inspection.
        if x['ref'] not in rows or (x['source_date'] or '') > (rows[x['ref']]['source_date'] or ''):
            rows[x['ref']] = x
    rows = list(rows.values())
    write_rows(rows, Path(out) / 'alimconfiance.parquet')
    dates = sorted(r['source_date'] for r in rows if r['source_date'])
    return dict(source='alimconfiance', licence=LICENCE, rows=len(rows), inspections=len(raw), skipped=why,
                oldest=dates[0] if dates else None, date=dates[-1] if dates else None)
