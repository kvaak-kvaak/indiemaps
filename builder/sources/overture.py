"""Overture Maps places (CDLA-Permissive-2.0), read straight from the public bucket by bounding box."""
import json
import re
from pathlib import Path

from builder import categories as C
from builder.common import UA, actions_only, grow, http_get, row, write_rows

LICENCE = 'CDLA-Permissive-2.0'
BUCKET = 'https://overturemaps-us-west-2.s3.amazonaws.com'


def listing(prefix, delimiter=''):
    body = http_get(f'{BUCKET}/?list-type=2&prefix={prefix}' + (f'&delimiter={delimiter}' if delimiter else '')).decode()
    return re.findall(r'<Prefix>([^<]+)</Prefix>', body), re.findall(r'<Key>([^<]+)</Key>', body)


def latest_release():
    prefixes, _ = listing('release/', '/')
    rels = sorted(p.split('/')[1] for p in prefixes if p.count('/') == 2)
    return rels[-1]


def normalize(r, release):
    cat = r.get('category')
    tags = C.from_overture(cat)
    tags['name'] = r['name']
    for k, v in (('phone', r.get('phone')), ('website', r.get('website')), ('brand', r.get('brand')),
                 ('brand:wikidata', r.get('brand_wikidata')), ('addr:postcode', r.get('postcode'))):
        if v:
            tags[k] = v
    return row(
        ref=f"ovt:{r['id']}", source='overture', name=r['name'], brand=r.get('brand'),
        brand_wikidata=r.get('brand_wikidata'), lat=r['lat'], lon=r['lon'], precision='aggregator',
        postcode=r.get('postcode'), city=r.get('city'), address=r.get('address'), phone=r.get('phone'),
        website=r.get('website'), source_date=release[:10], tags=tags,
        extra={k: v for k, v in dict(confidence=r.get('confidence'), meta_confidence=r.get('meta_confidence'),
                                     operating_status=r.get('operating_status'),
                                     datasets=r.get('datasets'), socials=r.get('socials'), category=cat,
                                     release=release).items() if v not in (None, [], '')},
    )


def fetch(region, cache, out):
    actions_only()
    import duckdb
    release = latest_release()
    _, keys = listing(f'release/{release}/theme=places/type=place/')
    files = [f'{BUCKET}/{k}' for k in keys if k.endswith('.parquet')]
    if not files:
        raise RuntimeError(f'no Overture place files for {release}')
    s, w, n, e = grow(region['bbox'], region['halo_m'])
    con = duckdb.connect(config={'custom_user_agent': UA})
    con.execute("INSTALL httpfs; LOAD httpfs; SET http_retries=8; SET http_timeout=120000;")
    cols = {c[0] for c in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{files[0]}')").fetchall()}
    cat = ('taxonomy."primary"' if 'taxonomy' in cols else 'basic_category' if 'basic_category' in cols
           else 'categories."primary"')
    status = 'operating_status' if 'operating_status' in cols else 'NULL'
    sql = f"""
      SELECT id, names."primary" AS name, {cat} AS category, confidence, {status} AS operating_status,
             brand.names."primary" AS brand, brand.wikidata AS brand_wikidata,
             addresses[1].freeform AS address, addresses[1].locality AS city, addresses[1].postcode AS postcode,
             phones[1] AS phone, websites[1] AS website, socials AS socials,
             list_distinct(list_transform(sources, lambda s: s.dataset)) AS datasets,
             CAST(list_min(list_transform(list_filter(sources, lambda s: lower(s.dataset) = 'meta'
                                                      AND coalesce(s.property, '') IN ('', '/')),
                                          lambda s: s.confidence)) AS DOUBLE) AS meta_confidence,
             (bbox.ymin + bbox.ymax) / 2 AS lat, (bbox.xmin + bbox.xmax) / 2 AS lon
      FROM read_parquet({json.dumps(files).replace('"', "'")})
      WHERE bbox.xmin >= {w} AND bbox.xmax <= {e} AND bbox.ymin >= {s} AND bbox.ymax <= {n}
        AND names."primary" IS NOT NULL
        AND (addresses[1].country = '{region['country']}' OR addresses[1].country IS NULL)
    """
    cur = con.execute(sql)
    names = [d[0] for d in cur.description]
    rows = [normalize(dict(zip(names, t)), release) for t in cur.fetchall()]
    write_rows(rows, Path(out) / 'overture.parquet')
    return dict(source='overture', licence=LICENCE, release=release, rows=len(rows), files=len(files),
                category_column=cat, date=release[:10])
