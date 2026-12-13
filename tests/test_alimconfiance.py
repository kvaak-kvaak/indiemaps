"""France's Alim'confiance inspections: the food register's role (D24)."""
import datetime
import urllib.parse

from builder import assemble, evidence
from builder.common import addr_key, address_country
from builder.sources import alimconfiance as A

from tests.test_assemble import AS_OF, REGION, rows

# The national dataset's shape (dgal.opendatasoft.com export_alimconfiance, read 13 Dec 2026), trimmed.
INSPECTION = {'app_libelle_etablissement': 'GAVROCHE', 'enseigne': 'GAVROCHE', 'siret': '98257301600028',
              'adresse_2_ua': '4 RUE DU MONT CENIS', 'code_postal': '75018', 'libelle_commune': 'Paris 18e  Arrondissement',
              'date_inspection': '2026-07-24T00:00:00+00:00', 'geores': {'lon': 2.34136, 'lat': 48.88687},
              'synthese_eval_sanit': 'Satisfaisant', 'app_libelle_activite_etablissement': ['Restaurants'], 'agrement': None,
              'date_de_cessation_bdnu': None, 'code_ua': '98257301600028_00001'}


def test_an_inspection_becomes_a_row():
    r, why = A.normalize(INSPECTION)
    assert why is None and r['ref'] == 'alim:98257301600028_00001' and r['name'] == 'GAVROCHE'
    assert (r['lat'], r['lon']) == (48.88687, 2.34136) and r['tags']['amenity'] == 'restaurant'
    assert r['address'] == '4 RUE DU MONT CENIS' and r['city'] == 'Paris 18e Arrondissement' and r['source_date'] == '2026-07-24'


def test_canteens_plants_and_closed_ones_stay_out():
    assert A.normalize(dict(INSPECTION, app_libelle_activite_etablissement=['Restauration collective']))[1] == 'not a venue'
    assert A.normalize(dict(INSPECTION, agrement='FR 75.118.001 CE'))[1] == 'not a venue'
    assert A.normalize(dict(INSPECTION, date_de_cessation_bdnu='2026-11-30'))[1] == 'ceased'
    assert A.normalize(dict(INSPECTION, geores=None))[1] == 'no name or position'
    assert A.tags_for('boulangerie patisserie') == {'shop': 'bakery'}
    assert A.tags_for('restauration rapide') == {'amenity': 'fast_food'}


def test_the_export_asks_for_the_area_only():
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(A.export_url([48.81, 2.22, 48.91, 2.47])).query)
    assert q['where'] == ['in_bbox(geores, 48.81, 2.22, 48.91, 2.47)'] and 'geores' in q['select'][0]


def test_french_street_abbreviations():
    try:
        address_country('FR')
        assert addr_key('101 AV DU GENERAL DE GAULLE') == addr_key('101 Avenue du Général de Gaulle')
        assert addr_key('4 RUE ST HONORE') == addr_key('4 Rue Saint-Honoré') == '4 rue saint honore'
        assert addr_key('12 BD HAUSSMANN, 75009 PARIS') == '12 boulevard haussmann'
    finally:
        address_country(None)
    assert addr_key('4 St Johns Rd') == '4 street johns road'


def test_an_inspection_confirms_a_place():
    r = rows()
    x, _ = A.normalize(dict(INSPECTION, app_libelle_etablissement='Papitos', geores={'lat': 51.54, 'lon': 0.7101}))
    r['alimconfiance'] = [x]
    places, audit, stats, _ = assemble.build(REGION, r, AS_OF, 0.77)
    assert x['ref'] in {p['id']: p for p in places}['osm:n1']['refs'] and stats['alimconfiance']['linked'] == 1
    e = evidence.item(x, datetime.date(2026, 12, 13))
    assert e['kind'] == 'inspected' and e['weight'] == 0.6
