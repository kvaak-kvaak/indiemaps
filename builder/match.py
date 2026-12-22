"""Cross-source name matcher v3 (decision D3; research/name-matching/REPORT.md).

Name similarity weights words by rarity over every name in the box, so a
shared rare word counts and a shared common one ("fish", "station") doesn't.
Rules, strictest first:

  equal          both names covered (>= 85% of word weight) by the other;
                 <= 150 m (75 m for chains), or <= 400 m (250 m) when postcode
                 or street+number agree
  contained      the shorter name covered by the longer with enough rare
                 information, or a chain brand that prefixes the other;
                 <= 75 m, or <= 250 m when postcode or street+number agree
  same-address   street+number equal and a rare word shared; <= 150 m
  equal-unique-far  a long, rare, non-chain name with exactly one twin within 3 km

Any rule fails when both postcodes are known and differ (except 'equal' at
<= 50 m), or when the candidate is a school, park or playground.
"""
import collections
import functools
import math
import re

from rapidfuzz.distance import JaroWinkler, Levenshtein

from builder.categories import host, kind, kind_conflict, search_only, vetoed
from builder.common import ADDRESS_COUNTRY, Grid, addr_key, fold, hav, postcode

SAME_SPOT_M = 15
BRAND_SPOT_M = 30
INFO_MIN = 7.0      # about: a word used by <= ~0.1% of names in the box
INFO_NEAR = 4.5     # allowed within 30 m
FAR_M = 3000
LOCAL_M = 150       # beyond this only an agreeing postcode or street address links two names
RARE_TOKEN = 6.5

GENERIC = {'the', 'and', 'ltd', 'limited', 'plc', 'llp', 'co', 'uk', 'restaurant', 'restaurants', 'cafe',
           'bar', 'takeaway', 'take', 'away', 'pub', 'bistro', 'company', 'group', 'of', 'at',
           'store', 'stores', 'shop', 'branch', 'mr', 'mrs', 'ms', 'miss'}
# The same kind of words where the area's country writes them (12 Dec), folded: 'Ravintola Juurakko' is
# 'Sodexo Juurakko', 'Asehuolto Mw Oy' is 'Asehuolto MW'. Only for that country, so Britain reads as before.
LOCAL_GENERIC = {
    'FI': {'ravintola', 'kahvila', 'kahvio', 'baari', 'pubi', 'kauppa', 'myymala', 'liike', 'oy', 'oyj', 'ab', 'ky',
           'tmi', 'ay', 'ry', 'ja', 'restaurant', 'cafe', 'kafe'},
    'SE': {'restaurang', 'kafe', 'kafeet', 'butik', 'butiken', 'affar', 'ab', 'hb', 'kb', 'och', 'restaurant'},
    'NO': {'restaurant', 'restauranten', 'kafe', 'kafeen', 'butikk', 'butikken', 'as', 'asa', 'da', 'ans', 'og'},
    'FR': {'brasserie', 'boutique', 'magasin', 'sarl', 'sas', 'sasu', 'eurl', 'sa', 'et', 'le', 'la', 'les', 'l',
           'du', 'de', 'des', 'd'},
    'BE': {'brasserie', 'boutique', 'magasin', 'winkel', 'bvba', 'bv', 'nv', 'sprl', 'srl', 'sa', 'vzw', 'asbl',
           'et', 'en', 'le', 'la', 'les', 'l', 'du', 'de', 'des', 'het', 'van'},
}
SHORT_HYPHEN = re.compile(r'\b(\w{1,3})-(\w{1,3})\b')
COOP = re.compile(r'\bco-?operative\b', re.I)
FORMAT = {'express', 'extra', 'metro', 'local', 'superstore', 'food', 'foodhall', 'petrol', 'supermarket',
          'convenience', 'pharmacy', 'kitchen'}
# Brand formats also in their plural-stripped spelling ('express' -> 'expres').
FORMAT |= {f[:-1] for f in FORMAT if len(f) >= 5 and f.endswith('s')}
SPLIT = re.compile(r'\s[-–|/+]\s|\s*/\s*|\s\+\s')
TRADING = re.compile(r'\b(?:t/a|ta|trading as)\b[:\s]+(.+)$', re.I)
ORDER = {'brand-at-address': 0, 'brand-on-spot': 0, 'equal': 0, 'contained': 1, 'same-address': 2, 'equal-unique-far': 3}


def core(name):
    """Trading name: after 't/a', before a ' - branch' suffix, without brackets."""
    n = name or ''
    m = TRADING.search(n)
    if m and ('/' in n[:m.start() + 4] or 'trading as' in n.lower()):
        n = m.group(1)
    n = re.sub(r'\([^)]*\)', ' ', n)
    return re.split(r'\s[-–|]\s', n)[0]


@functools.lru_cache(maxsize=1 << 18)
def aliases(name):
    out = [name]
    out += re.findall(r'\(([^)]+)\)', name)
    m = re.search(r'\b(?:t/a|trading as)\b[:\s]+(.+)$', name, re.I)
    if m:
        out.append(m.group(1))
    parts = SPLIT.split(name)
    if len(parts) > 1:
        out += parts
    return tuple(a for a in dict.fromkeys(x.strip() for x in out) if a and re.search(r'\w', a))


def ntoks(name, heads=(), locality=()):
    name = COOP.sub('coop', SHORT_HYPHEN.sub(r'\1\2', name or ''))
    out = []
    local = LOCAL_GENERIC.get(ADDRESS_COUNTRY['country'], ())
    for t in fold(core(name)).split():
        if t in GENERIC or t in local or t in locality:
            continue
        if len(t) >= 5 and t.endswith('s'):
            t = t[:-1]
        out.append(t)
    # glue runs of 1-2 letter tokens ("ta ko" -> "tako")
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


def cand(r):
    """A source row as a match candidate."""
    return dict(ref=r['ref'], name=r['name'], brand=r.get('brand'), lat=r['lat'], lon=r['lon'],
                pc=postcode(r.get('postcode')) or postcode(r.get('address')),
                addr=addr_key(r.get('address')), veto=vetoed(r.get('tags') or {}), host=host(r.get('tags')),
                kind=kind(r.get('tags')), bike=search_only(r.get('tags')))


class Namer:
    def __init__(self, records, locality=()):
        self.locality = {fold(w).replace(' ', '') for w in locality} | {fold(w) for w in locality}
        self.cache = {}
        self.heads = {'coop'}
        for r in records:
            if r.get('brand'):
                t = ntoks(r['brand'], locality=self.locality)
                if t and len(t[0]) >= 4:
                    self.heads.add(t[0])
        self.brands = set()
        for r in records:
            if r.get('brand'):
                c = ''.join(self.toks(r['brand']))
                if len(c) >= 3:
                    self.brands.add(c)
        self.df = collections.Counter()
        for r in records:
            self.df.update(set(self.toks(r['name'])))
        self.n = len(records)

    def toks(self, name):
        t = self.cache.get(name)
        if t is None:
            t = self.cache[name] = tuple(ntoks(name, self.heads, self.locality))
        return t

    def key(self, name):
        return ''.join(self.toks(name))

    def is_brand(self, name):
        t = self.toks(name)
        return ''.join(t) in self.brands or (len(t) == 1 and t[0] in self.heads)

    def idf(self, t):
        return math.log((self.n + 1) / (self.df.get(t, 0) + 1))

    def cover(self, a, b):
        """Weight share of tokens in a that find a partner in b, and their information."""
        tot = got = 0.0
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
        return (got / tot if tot else 0.0), got

    def compare(self, na, nb):
        best = (None, 0.0)
        rank = {'equal': 0, 'contained': 1, 'partial': 2, None: 3}
        for x in aliases(na or ''):
            for y in aliases(nb or ''):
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


def decide(namer, x, y, d):
    # A school, park or playground is never the target of another kind's name,
    # but two schools (or two parks) may be one place.
    if y.get('veto') and not x.get('veto'):
        return None
    # A city-bike station links only with another (D26).
    if bool(x.get('bike')) != bool(y.get('bike')):
        return None
    pc_both = bool(x.get('pc') and y.get('pc'))
    pc_same = pc_both and x['pc'] == y['pc']
    sector_same = pc_both and x['pc'][:-2] == y['pc'][:-2]
    addr_same = bool(x.get('addr') and y.get('addr') and x['addr'] == y['addr'])
    if d > LOCAL_M and not (pc_same or addr_same):
        return None     # every rule below needs this; match() leaves such pairs out unasked
    rel, info = namer.compare(x['name'], y['name'])
    if y.get('host') and not x.get('host') and rel != 'equal':
        return None
    # Same brand and the same kind of business, at the same street address ('Premier' at SOS
    # Convenience Store) or on the same spot ('Harvester' 17 m from The Shorehouse, brand Harvester).
    if y.get('brand') and ((addr_same and d <= 150) or d <= BRAND_SPOT_M) \
            and not kind_conflict(x.get('kind'), y.get('kind')) \
            and namer.compare(x.get('brand') or x['name'], y['brand'])[0] in ('equal', 'contained'):
        return 'brand-at-address' if addr_same else 'brand-on-spot'
    # Postcodes. A different sector rules a link out unless the names are equal and close, or the
    # two sit on the same spot (aggregators give office addresses). A different unit in the same
    # sector is common between sources and only rules out the long-distance agreement paths.
    if pc_both and not sector_same and not ((rel == 'equal' and d <= 50) or (rel in ('equal', 'contained') and d <= SAME_SPOT_M)):
        return None
    if pc_both and not pc_same and rel != 'equal' and d > SAME_SPOT_M and not addr_same:
        return None
    agree = pc_same or addr_same
    chain = namer.is_brand(x['name']) or namer.is_brand(y['name'])
    if rel == 'equal' and (d <= (75 if chain else 150) or (agree and d <= (250 if chain else 400))):
        return 'equal'
    if rel == 'contained' and (info >= INFO_MIN or d <= 30) and (d <= 75 or (agree and d <= 250)):
        return 'contained'
    # One shared word is enough at a British street address, which carries its unit number. Elsewhere a
    # block or a mall shares one street address: 'St1 Lauttasaari' is not 'CAP-Autokoulu Lauttasaari'
    # at Heikkiläntie 12, so the name must be contained (12 Dec).
    if (rel == 'contained' or (rel == 'partial' and ADDRESS_COUNTRY['country'] in (None, 'GB'))) \
            and addr_same and d <= 150:
        return 'same-address'
    return None


class Near:
    """The ys decide() can link to an x within radius: every y within LOCAL_M, and further out only
    those with the same postcode or street address (found by index, not by distance). They come in
    the order a plain search over 0.004-degree cells gave, so ties resolve as they always have."""

    def __init__(self, ys):
        self.grid = Grid(ys, cell=0.001)
        self.order = {id(y): (int(y['lat'] / 0.004), int(y['lon'] / 0.004), n) for n, y in enumerate(ys)}
        self.by_pc, self.by_addr = collections.defaultdict(list), collections.defaultdict(list)
        for y in ys:
            if y.get('pc'):
                self.by_pc[y['pc']].append(y)
            if y.get('addr'):
                self.by_addr[y['addr']].append(y)

    def __call__(self, x, radius):
        out = list(self.grid.near(x['lat'], x['lon'], min(radius, LOCAL_M)))
        if radius > LOCAL_M:
            seen = {id(y) for y, _ in out}
            for y in self.by_pc.get(x.get('pc'), []) + self.by_addr.get(x.get('addr'), []):
                if id(y) not in seen:
                    seen.add(id(y))
                    d = hav(x['lat'], x['lon'], y['lat'], y['lon'])
                    if LOCAL_M < d <= radius:
                        out.append((y, d))
        out.sort(key=lambda yd: self.order[id(yd[0])])
        return out


def rank(x, rule, y, d):
    """Order of candidate links: the stronger rule, then the same name as written, then the nearer.
    A supermarket's own register entry ('Asda', 'Tesco Extra') belongs to the store of that name,
    not to the café or pharmacy beside it whose name only adds a word (8 Dec: about half of the
    wrong links outside the key's own errors were such store complexes)."""
    same = fold(x['name'] or '').replace(' ', '') == fold(y['name'] or '').replace(' ', '')
    return ORDER[rule], not same, d


def unique_far(namer, x, by_key, xs_key, radius):
    """('equal-unique-far', y, metres) for a long, rare, non-chain name with exactly one twin among
    the ys within FAR_M and none among the xs, beyond radius; else None."""
    c = namer.key(x['name'])
    if len(c) < 5 or namer.is_brand(x['name']) or sum(namer.idf(t) for t in namer.toks(x['name'])) < INFO_MIN:
        return None
    far = [(y, hav(x['lat'], x['lon'], y['lat'], y['lon'])) for y in by_key.get(c, ())]
    far = [(y, d) for y, d in far if d <= FAR_M]
    twins = [o for o in xs_key[c] if hav(o['lat'], o['lon'], x['lat'], x['lon']) <= FAR_M]
    if len(far) != 1 or len(twins) != 1 or far[0][1] <= radius or far[0][0].get('veto'):
        return None
    y, d = far[0]
    if x.get('pc') and y.get('pc') and x['pc'][:-3] != y['pc'][:-3]:
        return None
    return ('equal-unique-far', y, d)


def match(namer, xs, ys, radius=400, proposals=False):
    """1:1 links {x ref: (rule, y, metres)}: each x takes its best y, each y keeps its best x.
    With proposals=True also returns every x's best y before the 1:1 step."""
    near = Near(ys)
    by_key = collections.defaultdict(list)
    for y in ys:
        by_key[namer.key(y['name'])].append(y)
    xs_key = collections.defaultdict(list)
    for x in xs:
        xs_key[namer.key(x['name'])].append(x)
    prop = {}
    for x in xs:
        best = None
        for y, d in near(x, radius):
            rule = decide(namer, x, y, d)
            if rule and (best is None or rank(x, rule, y, d) < rank(x, *best)):
                best = (rule, y, d)
        # A unique twin of a rare name further out: taken when nothing near matched, or when only a
        # weaker rule did and the twin has x's own postcode. 'Payless' belongs to 'Payless Food
        # Express' next door, not to a 'Payless' 2 km off; 'The Green Barn Farm Shop', registered at
        # its rural postcode's centre, is the one 870 m off with that postcode, not 'The Acorn Café
        # at Green Barn Farm' 16 m away (8 Dec).
        far = unique_far(namer, x, by_key, xs_key, radius)
        if far and (best is None or (ORDER[best[0]] > 0 and x.get('pc') and x['pc'] == far[1].get('pc'))):
            best = far
        if best:
            prop[x['ref']] = best
    taken = {}
    by_ref = {x['ref']: x for x in xs}
    for xref, (rule, y, d) in prop.items():
        cur = taken.get(y['ref'])
        if cur is None or rank(by_ref[xref], rule, y, d) < rank(by_ref[cur[0]], cur[1], y, cur[2]):
            taken[y['ref']] = (xref, rule, d)
    links = {xref: v for xref, v in prop.items() if taken[v[1]['ref']][0] == xref}
    return (links, prop) if proposals else links
