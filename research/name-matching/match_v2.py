"""Candidate matcher v3 (v2 + aliases, brand formats, far unique names), scored against OSM fhrs:id links. Offline, read-only.

Usage: .venv/bin/python research/name-matching/match_v2.py OUT_DIR

Name similarity weights words by rarity (inverse document frequency over
every name in the box), so a shared rare word ("Papitos", "Belweder")
counts and a shared common one ("fish", "station", "chinese") doesn't.
Rules, strictest first:

  equal       both names covered (>= 85% of word weight) by the other
              <= 150 m, or <= 400 m when postcode or street+number agree
  contained   the shorter name covered by the longer, with enough rare
              information, or a chain brand that is a prefix of the other
              <= 75 m, or <= 250 m when postcode or street+number agree
  same-address  street+number equal and at least one rare word shared
              <= 150 m
Any rule fails when both postcodes are known and differ (except 'equal' at
<= 50 m), or when the candidate is a school, park or playground.
"""
import collections
import json
import math
import os
import random
import re
import sys

from rapidfuzz.distance import JaroWinkler, Levenshtein

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import study as S  # noqa: E402

random.seed(11)
INFO_MIN = 7.0      # about: a word used by <= ~0.1% of names in the box
INFO_NEAR = 4.5     # allowed within 30 m
FAR_M = 3000
RARE_TOKEN = 6.5


SHORT_HYPHEN = re.compile(r'\b(\w{1,3})-(\w{1,3})\b')
COOP = re.compile(r'\bco-?operative\b', re.I)
FORMAT = {'express', 'extra', 'metro', 'local', 'superstore', 'food', 'foodhall', 'petrol', 'supermarket',
          'convenience', 'pharmacy', 'kitchen'}
SPLIT = re.compile(r'\s[-–|/+]\s|\s*/\s*|\s\+\s')


def aliases(name):
    out = [name]
    out += re.findall(r'\(([^)]+)\)', name)
    m = re.search(r'\b(?:t/a|trading as)\b[:\s]+(.+)$', name, re.I)
    if m:
        out.append(m.group(1))
    parts = SPLIT.split(name)
    if len(parts) > 1:
        out += parts
    return [a for a in dict.fromkeys(x.strip() for x in out) if a and re.search(r'\w', a)]


def ntoks(name, heads=()):
    name = COOP.sub('coop', SHORT_HYPHEN.sub(r'\1\2', name or ''))
    out = []
    for t in S.fold(S.core(name)).split():
        if t in S.GENERIC or t in S.LOCALITY:
            continue
        if len(t) >= 5 and t.endswith('s'):
            t = t[:-1]
        out.append(t)
    # glue runs of 1-2 letter tokens ("ta ko" -> "tako", "af o" -> "afo")
    glued, buf = [], ''
    for t in out:
        if len(t) <= 2 and not t.isdigit():
            buf += t
            continue
        if buf:
            glued.append(buf)
            buf = ''
        glued.append(t)
    if buf:
        glued.append(buf)
    if glued and glued[0] in heads and len(glued) > 1:
        glued = [glued[0]] + [t for t in glued[1:] if t not in FORMAT]
    return glued


class Namer:
    def __init__(self, records):
        self.heads = {'coop'}
        for r in records:
            if r.get('brand'):
                t = ntoks(r['brand'])
                if t and len(t[0]) >= 4:
                    self.heads.add(t[0])
        self.brands = set()
        for r in records:
            if r.get('brand'):
                c = ''.join(self.toks(r['brand']))
                if len(c) >= 3:
                    self.brands.add(c)
        df = collections.Counter()
        for r in records:
            df.update(set(self.toks(r['name'])))
        self.n = len(records)
        self.df = df

    def toks(self, name):
        return ntoks(name, self.heads)

    def is_brand(self, name):
        t = self.toks(name)
        return ''.join(t) in self.brands or (len(t) == 1 and t[0] in self.heads)

    def idf(self, t):
        return math.log((self.n + 1) / (self.df.get(t, 0) + 1))

    def cover(self, a, b):
        """Weight share of tokens in a that find a partner in b; info of matched tokens."""
        tot = got = info = 0.0
        for t in a:
            w = self.idf(t)
            tot += w
            best = 0.0
            for u in b:
                if t == u:
                    best = 1.0
                    break
                if len(t) >= 5 and len(u) >= 5 and (Levenshtein.distance(t, u) <= 1
                                                    or JaroWinkler.similarity(t, u) >= 0.94):
                    best = max(best, 0.9)
            got += w * best
            info += w * best
        return (got / tot if tot else 0.0), info

    def compare(self, na, nb):
        best = (None, 0.0)
        rank = {'equal': 0, 'contained': 1, 'partial': 2, None: 3}
        for x in aliases(na):
            for y in aliases(nb):
                r = self.compare1(x, y)
                if (rank[r[0]], -r[1]) < (rank[best[0]], -best[1]):
                    best = r
        return best

    def compare1(self, na, nb):
        a, b = self.toks(na), self.toks(nb)
        if not a or not b:
            return None, 0.0
        ca, cb = ''.join(a), ''.join(b)
        if ca == cb:
            return 'equal', sum(self.idf(t) for t in a)
        ab, info_ab = self.cover(a, b)
        ba, info_ba = self.cover(b, a)
        if ab >= 0.85 and ba >= 0.85:
            return 'equal', max(info_ab, info_ba)
        short_cov, info = (ab, info_ab) if len(ca) <= len(cb) else (ba, info_ba)
        shorter, longer = (ca, cb) if len(ca) <= len(cb) else (cb, ca)
        if short_cov >= 0.85 and info >= INFO_NEAR:
            return 'contained', info
        lt = b if len(ca) <= len(cb) else a
        if len(shorter) >= 6 and any(''.join(lt[i:j]) == shorter
                                     for i in range(len(lt)) for j in range(i + 1, len(lt) + 1)):
            return 'contained', self.idf(shorter)
        if shorter in self.brands and longer.startswith(shorter):
            return 'contained', 99.0
        rare_shared = max((self.idf(t) for t in set(a) & set(b)), default=0.0)
        if rare_shared >= RARE_TOKEN:
            return 'partial', rare_shared
        return None, 0.0


ORDER = {'equal': 0, 'contained': 1, 'same-address': 2, 'equal-unique-far': 3}


def decide(namer, x, y, d):
    if y.get('veto'):
        return None
    rel, info = namer.compare(x['name'], y['name'])
    pc_both = bool(x.get('pc') and y.get('pc'))
    pc_same = pc_both and x['pc'] == y['pc']
    addr_same = bool(x.get('addr') and y.get('addr') and x['addr'] == y['addr'])
    if pc_both and not pc_same and not (rel == 'equal' and d <= 50):
        return None
    agree = pc_same or addr_same
    chain = namer.is_brand(x['name']) or namer.is_brand(y['name'])
    if rel == 'equal' and (d <= (75 if chain else 150) or (agree and d <= (250 if chain else 400))):
        return 'equal'
    if rel == 'contained' and (info >= INFO_MIN or d <= 30) and (d <= 75 or (agree and d <= 250)):
        return 'contained'
    if rel in ('contained', 'partial') and addr_same and d <= 150:
        return 'same-address'
    return None


def match(namer, xs, ys, radius=400, one_to_one=True):
    """Each x takes its best y; then 1:1 by keeping, per y, the x with the best (rule, distance)."""
    grid = S.Grid(ys)
    by_c = collections.defaultdict(list)
    for y in ys:
        by_c[''.join(namer.toks(y['name']))].append(y)
    xs_c = collections.defaultdict(list)
    for x in xs:
        xs_c[''.join(namer.toks(x['name']))].append(x)
    prop = {}
    for x in xs:
        c = ''.join(namer.toks(x['name']))
        if len(c) >= 5 and not namer.is_brand(x['name']) and sum(namer.idf(t) for t in namer.toks(x['name'])) >= INFO_MIN:
            far = [(y, S.hav((x['lat'], x['lon']), (y['lat'], y['lon']))) for y in by_c.get(c, ())]
            far = [(y, d) for y, d in far if d <= FAR_M]
            twins = [o for o in xs_c[c] if S.hav((o['lat'], o['lon']), (x['lat'], x['lon'])) <= FAR_M]
            if len(far) == 1 and len(twins) == 1 and far[0][1] > radius and not far[0][0].get('veto'):
                y, d = far[0]
                if not (x.get('pc') and y.get('pc') and x['pc'][:-3] != y['pc'][:-3]):
                    prop[x['id']] = ('equal-unique-far', y, d)
                    continue
        best = None
        for y, d in grid.near(x['lat'], x['lon'], radius):
            rule = decide(namer, x, y, d)
            if rule and (best is None or (ORDER[rule], d) < (ORDER[best[0]], best[2])):
                best = (rule, y, d)
        if best:
            prop[x['id']] = best
    taken = {}
    for xid, (rule, y, d) in prop.items():
        cur = taken.get(y['id'])
        if cur is None or (ORDER[rule], d) < (ORDER[cur[1]], cur[2]):
            taken[y['id']] = (xid, rule, d)
    if not one_to_one:
        return dict(prop), prop
    return {xid: (rule, y, d) for xid, (rule, y, d) in prop.items()
            if taken[y['id']][0] == xid}, prop


def v1_rule(x, y, d):
    lv = S.level(x['name'], y['name'])
    return lv if lv and d <= 300 else None


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    pcs = S.postcode_points()
    src = {'osm': S.load_osm(), 'overture': S.load_overture(), 'atp': S.load_atp(), 'parquet': S.load_parquet()}
    fsa, _ = S.load_fsa(pcs)
    src['fsa'] = [r for r in fsa if r['in_scope']]
    namer = Namer([r for rs in src.values() for r in rs])
    report = {}

    # ---------- gold: OSM fhrs:id
    osm_by_fhrs = {}
    for o in src['osm']:
        for f in (o.get('fhrs') or '').split(';'):
            if f.strip().isdigit():
                osm_by_fhrs[f.strip()] = o
    fsa_ids = {r['id'] for r in src['fsa']}
    gold = {fid: o for fid, o in osm_by_fhrs.items() if fid in fsa_ids}
    fsa_by_id = {r['id']: r for r in src['fsa']}
    gp = [(fsa_by_id[f], o, S.hav((fsa_by_id[f]['lat'], fsa_by_id[f]['lon']), (o['lat'], o['lon'])))
          for f, o in gold.items()]
    exact = sum(1 for f, o, _ in gp if f['name'].strip().lower() == o['name'].strip().lower())
    dists = sorted(d for *_, d in gp)
    lv = collections.Counter(S.level(f['name'], o['name']) or 'none' for f, o, _ in gp)
    v2rel = collections.Counter(namer.compare(f['name'], o['name'])[0] or 'none' for f, o, _ in gp)
    report['gold'] = dict(
        osm_with_fhrs=len(osm_by_fhrs), pairs_in_scope=len(gp),
        names_identical_ignoring_case=exact,
        v1_name_level=dict(lv), v2_name_relation=dict(v2rel),
        distance_m={q: round(dists[int(q / 100 * (len(dists) - 1))]) for q in (50, 75, 90, 95, 99)},
        over_300m=sum(d > 300 for d in dists))

    def score(name, pairs):
        """pairs: fsa id -> osm record. Precision on predictions whose OSM side carries an fhrs:id."""
        judged = right = 0
        wrong = []
        for fid, o in pairs.items():
            ofh = {f.strip() for f in (o.get('fhrs') or '').split(';') if f.strip()}
            if ofh:
                judged += 1
                if fid in ofh:
                    right += 1
                else:
                    wrong.append((fsa_by_id[fid]['name'], o['name'], sorted(ofh)))
        found = sum(1 for fid, o in gold.items() if pairs.get(fid) is o)
        report.setdefault('scores', {})[name] = dict(
            predicted=len(pairs), judged=judged, precision=round(right / judged, 3) if judged else None,
            gold_recall=round(found / len(gold), 3), gold_found=found)
        return wrong

    # v1 levels (study.py), best by level then distance, no 1:1
    grid = S.Grid(src['osm'])
    v1 = {k: {} for k in ('L0-L1 <=100m', 'L0-L3 <=300m')}
    for x in src['fsa']:
        cands = []
        for y, d in grid.near(x['lat'], x['lon'], 300):
            l = S.level(x['name'], y['name'])
            if l:
                cands.append((S.LEVELS.index(l), d, y))
        if cands:
            i, d, y = min(cands, key=lambda c: (c[0], c[1]))
            v1['L0-L3 <=300m'][x['id']] = y
            strict = [c for c in cands if c[0] <= 1 and c[1] <= 100]
            if strict:
                v1['L0-L1 <=100m'][x['id']] = min(strict, key=lambda c: c[1])[2]
    for k, v in v1.items():
        score('v1 ' + k, v)
    m1, _ = match(namer, src['fsa'], src['osm'])
    score('v3 1:1', {k: v[1] for k, v in m1.items()})
    m, prop = match(namer, src['fsa'], src['osm'], one_to_one=False)
    wrong = score('v3 many FSA to one place', {k: v[1] for k, v in m.items()})
    report['v2_rule_mix_fsa_osm'] = dict(collections.Counter(v[0] for v in m.values()))
    missed = [(f['name'], o['name'], round(d)) for (f, o, d) in gp if m.get(f['id'], (0, None))[1] is not o]

    # ---------- all pairs with v2
    pairs = [('fsa', 'osm'), ('fsa', 'overture'), ('fsa', 'atp'), ('parquet', 'osm'), ('parquet', 'overture'),
             ('parquet', 'fsa'), ('parquet', 'atp'), ('osm', 'overture'), ('atp', 'osm'), ('atp', 'overture')]
    links = {}
    samples = {}
    for a, b in pairs:
        mm, _ = match(namer, src[a], src[b], one_to_one=(a != 'fsa'))
        links[(a, b)] = mm
        report.setdefault('v2_pairs', {})[f'{a}->{b}'] = dict(
            n=len(src[a]), matched=len(mm), share=round(len(mm) / len(src[a]), 3),
            rules=dict(collections.Counter(v[0] for v in mm.values())))
        nonexact = [(next(r for r in src[a] if r['id'] == k)['name'], v[1]['name'], round(v[2]), v[0])
                    for k, v in mm.items()]
        nonexact = [t for t in nonexact if t[0].strip().lower() != t[1].strip().lower()]
        samples[f'{a}->{b}'] = random.sample(nonexact, min(30, len(nonexact)))

    # ---------- parquet: any source, and triangle agreement (parquet->X, parquet->Y, X->Y agree?)
    pq_any = sum(1 for r in src['parquet'] if any(r['id'] in links[('parquet', b)]
                                                  for b in ('osm', 'overture', 'fsa', 'atp')))
    tri = collections.Counter()
    for r in src['parquet']:
        f = links[('parquet', 'fsa')].get(r['id'])
        o = links[('parquet', 'osm')].get(r['id'])
        if f and o:
            fo = links[('fsa', 'osm')].get(f[1]['id'])
            tri['fsa+osm both found'] += 1
            tri['...and FSA->OSM link agrees'] += bool(fo and fo[1] is o[1])
            tri['...and OSM fhrs:id agrees'] += f[1]['id'] in (o[1].get('fhrs') or '').split(';')
            tri['...OSM has an fhrs:id at all'] += bool(o[1].get('fhrs'))
    report['parquet_any_source'] = dict(n=len(src['parquet']), matched=pq_any, og_ta_matches=334)
    report['fsa_any_spatial'] = dict(n=len(src['fsa']), matched=sum(
        1 for r in src['fsa'] if any(r['id'] in links[('fsa', b)] for b in ('osm', 'overture', 'atp'))))
    report['parquet_triangle'] = dict(tri)

    json.dump(report, open(out + '/v3-results.json', 'w'), indent=1)
    with open(out + '/v3-samples.txt', 'w') as fh:
        fh.write(f'## FSA->OSM v2 predictions that contradict the OSM fhrs:id ({len(wrong)})\n')
        for w in wrong:
            fh.write(f'  {w[0]!r:42.42} | {w[1]!r:42.42} | osm fhrs:id {w[2]}\n')
        fh.write(f'\n## gold pairs v2 did not find ({len(missed)})\n')
        for t in missed:
            fh.write(f'  {t[0]!r:42.42} | {t[1]!r:42.42} | {t[2]} m\n')
        for k, rows in samples.items():
            fh.write(f'\n## {k}: sample of non-identical names accepted\n')
            for t in rows:
                fh.write(f'  {t[0]!r:42.42} | {t[1]!r:42.42} | {t[2]:4d} m | {t[3]}\n')
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
