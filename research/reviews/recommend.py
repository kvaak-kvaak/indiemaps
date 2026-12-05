"""How many places get a Recommended badge under each rule? Offline, read-only.

Usage: .venv/bin/python research/reviews/recommend.py docs/restaurants.parquet
"""
import collections
import math
import sys

import pyarrow.parquet as pq

Z = 1.6448536269514722          # one-sided 95%
LEVELS = ('excellent', 'very_good', 'average', 'poor', 'terrible')


def wilson_lower(pos, n, z=Z):
    if n == 0:
        return 0.0
    p = pos / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def main():
    t = pq.read_table(sys.argv[1], columns=['country', 'latitude', *LEVELS]).to_pylist()
    rows = []
    for r in t:
        if r['latitude'] is None:
            continue
        c = [int(r[k] or 0) for k in LEVELS]
        rows.append((r['country'], c))
    uk_fi = {'England', 'Scotland', 'Wales', 'Northern Ireland', 'Finland'}
    stars_all = [0] * 5
    for _, c in rows:
        for i in range(5):
            stars_all[i] += c[i]
    prior = sum((5 - i) * stars_all[i] for i in range(5)) / sum(stars_all)

    def rules(c):
        n = sum(c)
        if n == 0:
            return None
        pos = c[0] + c[1]
        weighted = (4 * c[0] + 3 * c[1] + 2 * c[2] + c[3]) / (4 * n)
        bayes = (10 * 4.125 + sum((5 - i) * c[i] for i in range(5))) / (10 + n)
        return dict(n=n, pos=pos / n, weighted=weighted, bayes=bayes, wl=wilson_lower(pos, n),
                    wl_exc=wilson_lower(c[0], n))

    for label, sel in (('UK + Finland', lambda k: k in uk_fi), ('All 24 countries', lambda k: True)):
        rs = [rules(c) for k, c in rows if sel(k)]
        total = len(rs)
        rated = [r for r in rs if r]
        r5 = [r for r in rated if r['n'] >= 5]
        print(f'\n=== {label}: {total} places with coordinates; {len(rated)} with any rated review; '
              f'{len(r5)} with >= 5 ({100 * len(r5) / total:.0f}%)')
        pos = sorted(r['pos'] for r in r5)
        print('  positive share (excellent + very good) among n>=5: '
              + ', '.join(f'p{q}={100 * pos[int(q / 100 * (len(pos) - 1))]:.0f}%' for q in (10, 25, 50, 75, 90)))
        avg = sorted(1 + 4 * r['weighted'] for r in r5)
        print(f'  average stars among n>=5: median {avg[len(avg) // 2]:.2f}; '
              f'{100 * sum(a >= 3.6 for a in avg) / len(avg):.0f}% at or above 3.6')

        def share(f):
            k = sum(1 for r in rated if f(r))
            return f'{k:7d}  {100 * k / len(r5):5.1f}% of places with >=5 reviews, {100 * k / total:5.1f}% of all places'
        print('  apps today (Fresh): weighted >= 65 and n >= 5     ', share(lambda r: r['n'] >= 5 and r['weighted'] >= 0.65))
        print('  OG: bayes >= 4.0 and n >= 5                       ', share(lambda r: r['n'] >= 5 and r['bayes'] >= 4.0))
        for thr in (0.70, 0.75, 0.80, 0.85, 0.90):
            print(f'  Wilson lower bound of positive share >= {thr:.2f}       ',
                  share(lambda r, t=thr: r['wl'] >= t))
    print(f'\nprior (mean stars over all rated reviews): {prior:.3f}')
    print('\nminimum reviews needed when every review is positive, and share needed at larger n:')
    for thr in (0.75, 0.80, 0.85, 0.90):
        n0 = next(n for n in range(1, 500) if wilson_lower(n, n) >= thr)
        need = []
        for n in (20, 50, 200, 1000):
            k = next((k for k in range(n + 1) if wilson_lower(k, n) >= thr), None)
            need.append(f'n={n}: {100 * k / n:.0f}%' if k is not None else f'n={n}: -')
        print(f'  >= {thr:.2f}: at least {n0} reviews; ' + ', '.join(need))


if __name__ == '__main__':
    main()
