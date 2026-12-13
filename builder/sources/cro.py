"""Ireland's Companies Registration Office (opendata.cro.ie, CC BY 4.0, keyless, daily): the role
Companies House has in Britain (DECISIONS D15, D25).

A place counts as supported when an active company with its name is registered at the place's own
Eircode (an Eircode is one address). Companies without an Eircode (mostly old or dissolved ones) are
not used. Evidence only: never creates or moves a pin.
The register is one zipped CSV of about 830,000 companies; each Irish area keeps the active ones in
its own Eircode routing areas (D02, A94), taken from the OSM and Overture rows fetched before it.
"""
import collections
import csv
import datetime
import io
import re
import zipfile
from pathlib import Path

from builder.common import actions_only, download, grow, inside, read_rows, row, write_rows

LICENCE = 'CC-BY-4.0'
ATTRIBUTION = 'Companies Registration Office Ireland (CC BY 4.0)'
URL = ('https://opendata.cro.ie/dataset/bf6f837d-0946-4c14-9a99-82cd6980c121/resource/'
       '3fef41bc-b8f4-4b10-8434-ce51c29b1bba/download/companies.csv.zip')
EIRCODE = re.compile(r'\b([AC-FHKNPRTV-Y]\d{2}|D6W)\s?([0-9AC-FHKNPRTV-Y]{4})\b', re.I)
ACTIVE = {'normal'}


def eircode(text):
    """'D02 W281' from any text holding one, upper case with one space; None without."""
    m = EIRCODE.search(str(text or ''))
    return f'{m.group(1).upper()} {m.group(2).upper()}' if m else None


def company(r):
    """One CSV row (headers folded to lower_case) as a row, or None (not active, no Eircode)."""
    if (r.get('company_status') or '').strip().lower() not in ACTIVE:
        return None
    code = eircode(r.get('eircode'))
    if not code:
        return None
    lines = [' '.join((r.get(f'company_address_{i}') or '').split()) for i in range(1, 5)]
    return row(ref=f"cro:{str(r.get('company_num') or '').strip()}", source='cro', name=(r.get('company_name') or '').strip(),
               precision='postcode', postcode=code, address=', '.join(x for x in lines if x) or None,
               source_date=(r.get('company_reg_date') or '')[:10] or None,
               extra=dict(postcode_key=code.replace(' ', ''), premises='eircode',
                          nace=str(r.get('nace_v2_code') or '').strip() or None))


def routing_keys(region, out):
    """The area's Eircode routing keys: those on at least three OSM or Overture rows in and around it."""
    box = grow(region['bbox'], region.get('halo_m', 0))
    n = collections.Counter()
    for name in ('osm', 'overture'):
        path = Path(out) / f'{name}.parquet'
        if path.exists():
            for r in read_rows(path):
                code = eircode(r.get('postcode')) or eircode(r.get('address'))
                if code and r['lat'] is not None and inside(box, r['lat'], r['lon']):
                    n[code[:3]] += 1
    return {k for k, v in n.items() if v >= 3}


def read_zip(path, keys):
    """(rows in the routing areas, companies scanned)."""
    rows, scanned = [], 0
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if not name.lower().endswith('.csv'):
                continue
            with z.open(name) as f:
                reader = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
                reader.fieldnames = [x.strip().lower().replace(' ', '_') for x in reader.fieldnames]
                for r in reader:
                    scanned += 1
                    c = company(r)
                    if c and c['postcode'][:3] in keys:
                        rows.append(c)
    return rows, scanned


def fetch(region, cache, out):
    if region.get('country') != 'IE':
        return dict(source='cro', rows=0, note='Ireland only')
    actions_only()
    keys = routing_keys(region, out)
    if not keys:
        return dict(source='cro', rows=0, note='no Eircode routing keys (OSM and Overture have none here)')
    today = datetime.date.today().isoformat()
    path = download(URL, Path(cache) / 'cro' / f'companies-{today}.csv.zip')
    try:
        rows, scanned = read_zip(path, keys)
    finally:
        path.unlink(missing_ok=True)
    if scanned < 500_000:
        raise RuntimeError(f'CRO: only {scanned} companies in the register')
    write_rows(rows, Path(out) / 'cro.parquet')
    return dict(source='cro', licence=LICENCE, date=today, rows=len(rows), scanned=scanned, routing_keys=sorted(keys))
