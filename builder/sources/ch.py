"""Companies House: active companies registered in the region's postcode areas (free monthly snapshot,
OGL-UK-3.0). Evidence only: never creates or moves a pin.

Fresh's rule 'supported_active_company_premises' (DECISIONS D15): a place is on the map when an active
company with its name has its registered office at the place's own premises: the same postcode and the
same number and street. A registered office elsewhere (an accountant's, a director's home) says nothing.

The snapshot is about 470 MB in seven zip parts. It is read on Actions only, one part at a time, and only
the region's rows are kept.
"""
import csv
import io
import re
import shutil
import zipfile
from pathlib import Path
from urllib.parse import urljoin

from builder.common import actions_only, addr_key, download, http_get, postcode, read_rows, row, write_rows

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


def normalize(r, date):
    lines = [(r.get(k) or '').strip() for k in ADDRESS]
    pc = (r.get('RegAddress.PostCode') or '').strip()
    sic = [s.split(' - ')[0] for s in (r.get(f'SICCode.SicText_{i}') or '' for i in range(1, 5)) if s and s != 'None Supplied']
    return row(ref='ch:' + r['CompanyNumber'].strip(), source='ch', name=(r.get('CompanyName') or '').strip(),
               precision='postcode', postcode=pc or None, address=', '.join(x for x in lines if x) or None,
               source_date=date,
               extra=dict(postcode_key=postcode(pc), premises=addr_key(*lines[:2]), sic=sic,
                          category=(r.get('CompanyCategory') or '').strip()))


def select(stream, areas, date):
    """Active companies whose registered postcode is in one of the areas, from one part's CSV."""
    reader = csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig'))
    reader.fieldnames = [f.strip() for f in reader.fieldnames]
    rows, n = [], 0
    for r in reader:
        n += 1
        if (r.get('CompanyStatus') or '').strip() != 'Active':
            continue
        m = AREA.match((r.get('RegAddress.PostCode') or '').strip())
        if m and m.group(1).upper() in areas:
            rows.append(normalize(r, date))
    return rows, n


def fetch(region, cache, out):
    areas = {a.upper() for a in region.get('ch_postcode_areas') or ()}
    if not areas:
        return dict(source='ch', rows=0, note='region has no ch_postcode_areas')
    actions_only()
    date, urls = latest()
    keep = Path(cache) / 'ch' / f"{date}-{'-'.join(sorted(areas))}.parquet"
    dest = Path(out) / 'ch.parquet'
    if keep.exists():
        shutil.copy(keep, dest)
        return dict(source='ch', licence=LICENCE, date=date, areas=sorted(areas), rows=len(read_rows(dest)), cached=True)
    rows, scanned = [], 0
    for url in urls:
        z = download(url, Path(cache) / 'ch' / 'tmp' / url.rsplit('/', 1)[-1])
        with zipfile.ZipFile(z) as archive:
            for name in archive.namelist():
                if name.lower().endswith('.csv'):
                    with archive.open(name) as f:
                        got, n = select(f, areas, date)
                        rows += got
                        scanned += n
        z.unlink()
    if scanned < 1_000_000:
        raise RuntimeError(f'Companies House: only {scanned} rows in the snapshot')
    write_rows(rows, dest)
    keep.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(dest, keep)
    return dict(source='ch', licence=LICENCE, date=date, areas=sorted(areas), parts=len(urls), scanned=scanned,
                rows=len(rows))
