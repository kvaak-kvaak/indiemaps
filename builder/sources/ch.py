"""Companies House: active companies registered in the region's postcode areas (free monthly snapshot,
OGL-UK-3.0). Evidence only: never creates or moves a pin.

Fresh's rule 'supported_active_company_premises' (DECISIONS D15): a place is on the map when an active
company with its name has its registered office at the place's own premises: the same postcode and the
same number and street. A registered office elsewhere (an accountant's, a director's home) says nothing.

The snapshot is about 470 MB in seven zip parts, read on Actions only, one part at a time, into one
national file of active companies per snapshot (cached, shared by every area). Each area keeps the
companies in its own postcode districts.
"""
import collections
import csv
import io
import re
import zipfile
from pathlib import Path
from urllib.parse import urljoin

import pyarrow as pa
import pyarrow.parquet as pq

from builder.common import actions_only, addr_key, download, grow, http_get, inside, postcode, read_rows, row, write_rows

LICENCE = 'OGL-UK-3.0'
INDEX = 'https://download.companieshouse.gov.uk/en_output.html'
PART = re.compile(r'href=["\']([^"\']*BasicCompanyData-(\d{4}-\d{2}-\d{2})-part\d+_\d+\.zip)["\']', re.I)
AREA = re.compile(r'^([A-Z]{1,2})\d', re.I)
ADDRESS = ('RegAddress.AddressLine1', 'RegAddress.AddressLine2', 'RegAddress.PostTown')


def latest():
    """(snapshot date, part URLs) of the newest monthly snapshot."""
    html = http_get(INDEX).decode('utf-8', 'replace')
    parts = PART.findall(html)
    if not parts:
        raise RuntimeError('Companies House: no snapshot parts on the download page')
    date = max(d for _, d in parts)
    return date, sorted({urljoin(INDEX, u) for u, d in parts if d == date})


COLUMNS = ('ref', 'name', 'postcode', 'outward', 'address', 'premises', 'sic', 'category')


def company(r):
    """One CSV row as a national-file record, or None (not active, no postcode)."""
    if (r.get('CompanyStatus') or '').strip() != 'Active':
        return None
    pc = (r.get('RegAddress.PostCode') or '').strip()
    key = postcode(pc)
    if not key:
        return None
    lines = [(r.get(k) or '').strip() for k in ADDRESS]
    sic = [x.split(' - ')[0] for x in (r.get(f'SICCode.SicText_{i}') or '' for i in range(1, 5)) if x and x != 'None Supplied']
    return dict(ref='ch:' + r['CompanyNumber'].strip(), name=(r.get('CompanyName') or '').strip(), postcode=pc,
                outward=key[:-3], address=', '.join(x for x in lines if x), premises=addr_key(*lines[:2]),
                sic=';'.join(sic), category=(r.get('CompanyCategory') or '').strip())


def national(cache):
    """(snapshot date, path): every active company with a postcode, one file per monthly snapshot."""
    date, urls = latest()
    path = Path(cache) / 'ch' / f'GB-{date}.parquet'
    if path.exists():
        return date, path
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix('.part')
    schema = pa.schema([(c, pa.string()) for c in COLUMNS])
    scanned, batch = 0, []
    with pq.ParquetWriter(part, schema, compression='zstd') as w:
        for url in urls:
            z = download(url, Path(cache) / 'ch' / 'tmp' / url.rsplit('/', 1)[-1])
            with zipfile.ZipFile(z) as archive:
                for name in archive.namelist():
                    if not name.lower().endswith('.csv'):
                        continue
                    with archive.open(name) as f:
                        reader = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
                        reader.fieldnames = [x.strip() for x in reader.fieldnames]
                        for r in reader:
                            scanned += 1
                            c = company(r)
                            if c:
                                batch.append(c)
                            if len(batch) >= 200_000:
                                w.write_table(pa.Table.from_pylist(batch, schema))
                                batch = []
            z.unlink()
        if batch:
            w.write_table(pa.Table.from_pylist(batch, schema))
    if scanned < 1_000_000:
        part.unlink()
        raise RuntimeError(f'Companies House: only {scanned} rows in the snapshot')
    part.replace(path)
    return date, path


def districts(region, out):
    """Postcode districts (SS9, W1) of the area: from the FSA register's rows in and around it."""
    if region.get('ch_postcode_districts'):
        return set(region['ch_postcode_districts'])
    path = Path(out) / 'fsa.parquet'
    if not path.exists():
        return set()
    box = grow(region['bbox'], region.get('halo_m', 0))
    n = collections.Counter(postcode(r['postcode'])[:-3] for r in read_rows(path)
                            if r['lat'] is not None and inside(box, r['lat'], r['lon']) and postcode(r['postcode']))
    return {d for d, k in n.items() if k >= 3}


def fetch(region, cache, out):
    if region['country'] != 'GB':
        return dict(source='ch', rows=0, note='Great Britain only')
    actions_only()
    wanted = districts(region, out)
    if not wanted:
        return dict(source='ch', rows=0, note='no postcode districts (the FSA register is missing)')
    date, path = national(cache)
    rows = [row(ref=c['ref'], source='ch', name=c['name'], precision='postcode', postcode=c['postcode'],
                address=c['address'] or None, source_date=date,
                extra=dict(postcode_key=postcode(c['postcode']), premises=c['premises'],
                           sic=[x for x in (c['sic'] or '').split(';') if x], category=c['category']))
            for c in pq.read_table(path, filters=[('outward', 'in', sorted(wanted))]).to_pylist()]
    write_rows(rows, Path(out) / 'ch.parquet')
    return dict(source='ch', licence=LICENCE, date=date, rows=len(rows), districts=len(wanted))
