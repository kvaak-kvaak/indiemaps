"""Ireland's company register: an active company registered at the place's own Eircode (D25)."""
import csv
import io
import zipfile

from builder import assemble
from builder.common import address_country
from builder.sources import cro

from tests.test_assemble import AS_OF, REGION, rows

COMPANY = {'company_num': '740778', 'company_name': 'PAPITOS LIMITED', 'company_status': 'Normal ',
           'company_reg_date': '2023-05-10T00:00:00', 'company_address_1': '17 Trinity Street Dublin 2',
           'company_address_2': 'Dublin 2', 'company_address_3': '', 'company_address_4': '', 'eircode': 'D02W281',
           'nace_v2_code': '5610'}


def test_eircodes_and_companies():
    assert cro.eircode('17 Trinity St, Dublin 2, D02W281') == 'D02 W281' and cro.eircode('d6w x123') == 'D6W X123'
    assert cro.eircode('Dublin 2') is None
    c = cro.company(COMPANY)
    assert c['ref'] == 'cro:740778' and c['postcode'] == 'D02 W281' and c['extra']['postcode_key'] == 'D02W281'
    assert c['address'] == '17 Trinity Street Dublin 2, Dublin 2' and c['source_date'] == '2023-05-10'
    assert cro.company(dict(COMPANY, company_status='Dissolved')) is None
    assert cro.company(dict(COMPANY, eircode='')) is None


def test_the_register_is_read_for_the_areas_routing_keys(tmp_path):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=[k.upper() if k == 'eircode' else k for k in COMPANY])
    w.writeheader()
    w.writerow({(k.upper() if k == 'eircode' else k): v for k, v in COMPANY.items()})
    w.writerow({(k.upper() if k == 'eircode' else k): v for k, v in dict(COMPANY, company_num='1', eircode='A94A2A4').items()})
    path = tmp_path / 'c.zip'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('companies.csv', buf.getvalue())
    got, scanned = cro.read_zip(path, {'D02'})
    assert scanned == 2 and [r['ref'] for r in got] == ['cro:740778']


def test_a_company_at_the_places_eircode_supports_it():
    r = rows()
    r['osm'] = [dict(x, postcode='D02 W281') if x['ref'] == 'osm:n1' else x for x in r['osm']]
    r['cro'] = [cro.company(COMPANY), cro.company(dict(COMPANY, company_num='2', company_name='OTHER NAME LIMITED'))]
    region = dict(REGION, country='IE')
    try:
        places, audit, stats, _ = assemble.build(region, r, AS_OF, 0.77)
    finally:
        address_country(None)
    p = {p['id']: p for p in places}['osm:n1']
    assert any(e['kind'] == 'company_premises' and e['source'] == 'cro' and e['ref'] == 'cro:740778' for e in p['evidence'])
    assert stats['cro']['places'] == 1
