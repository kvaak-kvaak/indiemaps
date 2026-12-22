"""The review cut (DECISIONS D4, D6, D7, D27): gap-fill facts and badges for food places, kept encrypted.

The cut (research/reviews/cut_v2.py: about 1.08 million rows in 24 countries; badges, diets,
cuisines, price level, stable amenities, opening hours; no counts, percentages, text or dump ids) is
a release asset of this public repository, encrypted with AES-256 (openssl, PBKDF2). The key is the
Actions secret REVIEW_CUT_KEY. The area job decrypts it in memory and keeps only its own country's
rows in its box: no readable copy is written to inputs/, the caches or the artifacts. Without the key
(an offline rebuild, a fork) places simply get no enrichment.
"""
import hashlib
import io
import os
import subprocess
import tarfile
from pathlib import Path

import pyarrow.parquet as pq

from builder.common import download, grow, inside, row

TAG = 'review-cut-v2'
URL = f'https://github.com/kvaak-kvaak/indiemaps/releases/download/{TAG}/review-cut-v2.tar.enc'
SHA256 = 'a303775397c9dfae7ec74937fb709f9a669d5c65524a2e65058a542db8928a1c'
KEY_ENV = 'REVIEW_CUT_KEY'
OPENSSL = ['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-md', 'sha256']
COUNTRIES = {'GB': ('England', 'Scotland', 'Wales', 'Northern_Ireland'), 'IE': ('Ireland',), 'FI': ('Finland',),
             'SE': ('Sweden',), 'DK': ('Denmark',), 'FR': ('France',), 'BE': ('Belgium',), 'NL': ('The_Netherlands',),
             'DE': ('Germany',), 'AT': ('Austria',), 'ES': ('Spain',), 'PT': ('Portugal',), 'IT': ('Italy',),
             'GR': ('Greece',), 'PL': ('Poland',), 'CZ': ('Czech_Republic',), 'SK': ('Slovakia',), 'HU': ('Hungary',),
             'RO': ('Romania',), 'BG': ('Bulgaria',), 'HR': ('Croatia',)}
FIELDS = ('price_level', 'cuisines', 'kinds', 'diets', 'amenities', 'meals', 'keywords', 'hours_json', 'badge')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 22):
            h.update(chunk)
    return h.hexdigest()


def decrypt(path):
    """The tar's bytes, in memory."""
    return subprocess.run(OPENSSL + ['-d', '-pass', f'env:{KEY_ENV}', '-in', str(path)],
                          capture_output=True, check=True).stdout


def tags(cut):
    kinds = cut.get('kinds') or []
    if 'Bakeries' in kinds:
        return {'shop': 'bakery'}
    return {'amenity': 'restaurant'}


def rows_from(tar_bytes, dirs, box):
    """Rows with a position inside box, from the country folders named in dirs."""
    out = []
    with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as t:
        for m in t.getmembers():
            parts = Path(m.name).parts
            if not (m.isfile() and m.name.endswith('.parquet') and any(p in {f'country={d}' for d in dirs} for p in parts)):
                continue
            for r in pq.read_table(io.BytesIO(t.extractfile(m).read())).to_pylist():
                if not (r.get('has_coords') and r.get('name') and inside(box, r['lat'], r['lon'])):
                    continue
                cut = {k: r.get(k) for k in FIELDS}
                # The ref lives only in memory: the dump's own ids are not kept (D4).
                out.append(row(ref=f'review:{len(out)}', source='reviews', name=r['name'], lat=r['lat'], lon=r['lon'],
                               precision='aggregator', address=r.get('address'), city=r.get('city'), tags=tags(cut),
                               extra={'cut': cut}))
    return out


def load(region, cache):
    """(rows, snapshot) for the area; no rows without the key or for a country the cut lacks."""
    if not os.environ.get(KEY_ENV):
        return [], dict(source='reviews', rows=0, note='no key here: no review enrichment')
    dirs = COUNTRIES.get(region.get('country'))
    if not dirs:
        return [], dict(source='reviews', rows=0, note='the review cut has no rows for this country')
    path = download(URL, Path(cache) / 'reviews' / f'{SHA256[:16]}.tar.enc')
    if sha256(path) != SHA256:
        path.unlink()
        raise RuntimeError('review cut: checksum differs from the one in reviews.py')
    rows = rows_from(decrypt(path), dirs, grow(region['bbox'], region.get('halo_m', 0)))
    return rows, dict(source='reviews', rows=len(rows), cut=TAG)
