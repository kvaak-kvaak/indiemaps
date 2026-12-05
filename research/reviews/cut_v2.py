"""Cut the review-site dump into per-country enrichment files, keeping what search needs.

Usage: .venv/bin/python research/reviews/cut_v2.py docs/restaurants.parquet data/ta-v2

Differences from the 2026-10 cut (indiemaps/data/ta-parts):
- keeps rows without coordinates (flagged), so they can be placed by
  postcode on Actions later;
- diets: vegetarian, vegan, gluten_free, halal, kosher, from the flags,
  special_diets and top_tags together;
- amenities: the feature values still likely to hold, as snake_case slugs
  (parking types not merged). Dropped as too changeable since the dump
  was made (decision D4): takeout, delivery, free wifi, television,
  waterfront, beach, drive thru, BYOB, private dining, cash only, card
  payments and gift cards;
- kinds: Dessert, Bakeries, Speciality Food Market (from top_tags);
- cuisines: the cuisines column plus cuisines that appear only in top_tags;
- meals, keywords and price_level, unchanged;
- reviews reduced to one value, `badge`: highly_recommended, recommended,
  okay or null (decisions D5, D7). Every field is gap-fill only (D6). No counts, percentages or review text leave this
  script.
Not kept: the dump's own row id (place ids are GERS and OSM), review
averages and subscores, popularity ranks, awards, price_range, claimed,
language columns.
"""
import collections
import math
import os
import re
import sys

import pyarrow as pa
import pyarrow.parquet as pq

PRICE = {'Cheap Eats', 'Mid-range', 'Fine Dining'}
DIET_LABELS = {'Vegetarian Friendly': 'vegetarian', 'Vegan Options': 'vegan', 'Gluten Free Options': 'gluten_free',
               'Halal': 'halal', 'Kosher': 'kosher'}
DIET_FLAGS = {'vegetarian_friendly': 'vegetarian', 'vegan_options': 'vegan', 'gluten_free': 'gluten_free'}
KINDS = {'Dessert', 'Bakeries', 'Speciality Food Market'}
NOT_KINDS = {'Quick Bites'}
STALE = {'takeout', 'delivery', 'free_wifi', 'television', 'waterfront', 'beach', 'drive_thru', 'byob',
         'private_dining', 'cash_only', 'accepts_credit_cards', 'accepts_visa', 'accepts_mastercard',
         'accepts_american_express', 'accepts_discover', 'digital_payments', 'gift_cards_available'}
Z = 1.6448536269514722  # one-sided 95%
OKAY, RECOMMENDED, HIGHLY = 0.65, 0.80, 0.90


def wilson_lower(pos, n):
    if n == 0:
        return 0.0
    p = pos / n
    return (p + Z * Z / (2 * n) - Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))) / (1 + Z * Z / n)


def badge(r):
    c = [int(r[k] or 0) for k in ('excellent', 'very_good', 'average', 'poor', 'terrible')]
    lb = wilson_lower(c[0] + c[1], sum(c))
    if lb >= HIGHLY:
        return 'highly_recommended'
    if lb >= RECOMMENDED:
        return 'recommended'
    return 'okay' if lb >= OKAY else None


def split(s):
    return [x.strip() for x in (s or '').split(',') if x.strip()]


def slug(s):
    return re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')


def main():
    src, out = sys.argv[1], sys.argv[2]
    t = pq.read_table(src).to_pylist()
    by_country = collections.defaultdict(list)
    for r in t:
        cuisines = split(r['cuisines'])
        tags = split(r['top_tags'])
        diets = {v for k, v in DIET_FLAGS.items() if r[k] == 'Y'}
        diets |= {DIET_LABELS[x] for x in split(r['special_diets']) + tags if x in DIET_LABELS}
        kinds = [x for x in tags if x in KINDS]
        extra = [x for x in tags if x not in PRICE and x not in DIET_LABELS and x not in KINDS
                 and x not in NOT_KINDS and x not in cuisines]
        by_country[r['country']].append(dict(
            name=r['restaurant_name'], address=r['address'], city=r['city'],
            lat=r['latitude'], lon=r['longitude'], has_coords=r['latitude'] is not None,
            price_level=r['price_level'] or None,
            cuisines=cuisines + extra, kinds=kinds,
            diets=sorted(diets),
            amenities=sorted({slug(x) for x in split(r['features'])} - STALE),
            meals=split(r['meals']),
            keywords=[k.lower() for k in split(r['keywords'])],
            hours_json=r['original_open_hours'] or None,
            badge=badge(r),
        ))
    schema = pa.schema([
        ('name', pa.string()), ('address', pa.string()), ('city', pa.string()),
        ('lat', pa.float64()), ('lon', pa.float64()), ('has_coords', pa.bool_()), ('price_level', pa.string()),
        ('cuisines', pa.list_(pa.string())), ('kinds', pa.list_(pa.string())), ('diets', pa.list_(pa.string())),
        ('amenities', pa.list_(pa.string())), ('meals', pa.list_(pa.string())),
        ('keywords', pa.list_(pa.string())), ('hours_json', pa.string()), ('badge', pa.string()),
    ])
    total = 0
    for country, rows in sorted(by_country.items()):
        d = os.path.join(out, 'country=' + country.replace(' ', '_'))
        os.makedirs(d, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), os.path.join(d, 'part.parquet'),
                       compression='zstd', compression_level=9)
        size = os.path.getsize(os.path.join(d, 'part.parquet'))
        total += size
        print(f'{country:18s} {len(rows):7d} rows  {size / 1e6:6.1f} MB')
    print(f'total {sum(len(v) for v in by_country.values())} rows, {total / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
