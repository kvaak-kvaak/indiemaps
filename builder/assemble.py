"""Places from source rows: OSM first, then ATP, then Overture; FSA attaches as evidence only.

Each place keeps every member row, so every field and position stays
traceable to its source (layer 1). Positions: provisional order below until
the step 1 measurement settles it (PLAN 5.3). Registry rows never place a pin.
"""
import collections
import re

from builder import evidence
from builder.categories import vetoed
from builder.common import ADDRESS_COUNTRY, addr_key, address_country, area_test, fold, grow, hav, inside, postcode
from builder.sources.cro import eircode
from builder import categories as C
from builder.common import Grid
from builder.match import INFO_MIN, SAME_SPOT_M, Namer, cand, decide, match

PIN_ORDER = {'survey': 0, 'building': 1, 'line': 2, 'brand': 3, 'aggregator': 4}
FIELD_ORDER = {'osm': 0, 'atp': 1, 'chain': 1, 'site': 2, 'servicemap': 2, 'overture': 3}
FIELDS = ('name', 'brand', 'brand_wikidata', 'phone', 'website', 'opening_hours', 'housenumber', 'street',
          'postcode', 'city', 'address')
OSM_DUPLICATE_M = 50
# Fresh's Overture contributor policy (pipeline/build.py, policy v5), measured on Southend in Sept-Oct 2026:
# Foursquare gives every place 0.77 and much of it is stale; AllThePlaces we read directly; Microsoft's UK
# listings are stale apart from parcel shops, post offices and DHL points.
OVERTURE_DROP = ('foursquare', 'alltheplaces')
MICROSOFT_KEEP = re.compile(r'\b(?:evri parcel ?shop|post office|dhl)\b', re.I)
CORROBORATE_M = 100
SECOND_LISTING_M = 1000


class Place:
    def __init__(self, anchor):
        self.id = anchor['ref']
        self.members = [anchor]
        self.links = []          # (source ref, rule, metres)

    def add(self, r, rule, metres):
        self.members.append(r)
        self.links.append(dict(ref=r['ref'], rule=rule, metres=round(metres, 1)))

    def pinned(self):
        return [m for m in self.members if m['source'] != 'fsa' and m['lat'] is not None]

    def position(self):
        m = min(self.pinned(), key=lambda m: (PIN_ORDER.get(m['precision'], 9), FIELD_ORDER.get(m['source'], 9)))
        return dict(lat=m['lat'], lon=m['lon'], source=m['source'], ref=m['ref'], precision=m['precision'])

    def position_ll(self):
        pos = self.position()
        return pos['lat'], pos['lon']

    def anchor_cand(self):
        """The place as a match target: its pin, its best name, its address."""
        c = cand(self.members[0])
        pos = self.position()
        brand = self.fields().get('brand')
        c.update(ref=self.id, lat=pos['lat'], lon=pos['lon'], brand=brand and brand['value'], kind=C.kind(self.tags()))
        if not c['addr']:
            c['addr'] = next((a for a in (cand(m)['addr'] for m in self.members if m['source'] != 'fsa') if a), None)
        return c

    def fields(self):
        out = {}
        ranked = sorted((m for m in self.members if m['source'] != 'fsa'), key=lambda m: FIELD_ORDER.get(m['source'], 9))
        for k in FIELDS:
            for m in ranked:
                if m.get(k):
                    out[k] = dict(value=m[k], source=m['source'], ref=m['ref'])
                    break
        return out

    def tags(self):
        """OSM tags: the anchor's, with gaps filled from ATP, then Overture."""
        out = {}
        for m in sorted(self.members, key=lambda m: FIELD_ORDER.get(m['source'], 9), reverse=True):
            if m['source'] == 'fsa':
                continue
            out.update({k: v for k, v in m['tags'].items() if not k.startswith('overture:')})
        osm = [m for m in self.members if m['source'] == 'osm']
        if osm:
            out.update(osm[0]['tags'])
        return out


def osm_duplicates(namer, rows):
    """Merge an OSM node and a way/relation of one venue: same name key, <= 50 m, not a chain. Node wins.
    Two nodes of one venue merge too, closer and only when nothing tells them apart (node_twins)."""
    by_key = collections.defaultdict(list)
    for r in rows:
        by_key[namer.key(r['name'])].append(r)
    merged = {}
    for key, group in by_key.items():
        if len(group) < 2 or len(key) < 4:
            continue
        nodes = [r for r in group if r['ref'].startswith('osm:n')]
        areas = [r for r in group if not r['ref'].startswith('osm:n')] if not namer.is_brand(group[0]['name']) else []
        to_node = {}
        for a in areas:
            near = [(hav(a['lat'], a['lon'], n['lat'], n['lon']), n) for n in nodes if n['ref'] not in to_node.values()
                    and not C.apart(a.get('tags'), n.get('tags'))]
            near = [x for x in near if x[0] <= OSM_DUPLICATE_M]
            if len(near) == 1:
                to_node[a['ref']] = near[0][1]['ref']
        twin = node_twins(nodes)
        merged.update({a: twin.get(n, n) for a, n in to_node.items()})
        merged.update(twin)
    return merged


MAPPED_TOGETHER = 5000   # node ids this close were uploaded within about a minute of each other
IDENTITY = (('addr:housenumber',), ('phone', 'contact:phone'), ('website', 'contact:website'), ('level',))


def identity(r, keys):
    t = r.get('tags') or {}
    v = next((t[k] for k in keys if t.get(k)), None)
    if v and keys[0] == 'website':
        v = re.sub(r'^https?://(www\.)?', '', v.strip().lower()).rstrip('/')
    elif v and keys[0] == 'phone':
        v = re.sub(r'\D', '', v)[-9:]
    return v


def twins(a, b):
    """Two OSM nodes of one name that say nothing different about who they are. Neighbouring shops
    of one business (Oliver Spencer at 58 and 62 Lamb's Conduit Street, an agent's sales and
    lettings offices) differ in a number, a phone, a website, a register id or a floor. Two nodes
    added in one sitting (ids close together) were put there on purpose: Southend's 'Vape Shop' and
    'Vape Store'. The names share their name key ('Hazev', 'Hazev Restaurant')."""
    if abs(int(a['ref'][5:]) - int(b['ref'][5:])) < MAPPED_TOGETHER:
        return False
    if C.kind_conflict(C.kind(a.get('tags')), C.kind(b.get('tags'))) or C.apart(a.get('tags'), b.get('tags')):
        return False
    fa, fb = (a.get('extra') or {}).get('fhrs_id'), (b.get('extra') or {}).get('fhrs_id')
    if fa and fb and str(fa).strip() != str(fb).strip():
        return False
    for keys in IDENTITY:
        va, vb = identity(a, keys), identity(b, keys)
        if va and vb and va != vb:
            return False
    return True


def node_twins(nodes):
    """{dropped node: kept node} for OSM's own duplicates: two nodes of one venue within SAME_SPOT_M
    (7 Dec: Byron, Gymkhana and Brasserie Zedel each mapped twice in Westminster). The node with more
    tags is kept; every member of a group must be a twin of every other."""
    groups = []
    for n in sorted(nodes, key=lambda r: (-len(r.get('tags') or {}), r['ref'])):
        for g in groups:
            if all(hav(n['lat'], n['lon'], m['lat'], m['lon']) <= SAME_SPOT_M and twins(n, m) for m in g):
                g.append(n)
                break
        else:
            groups.append([n])
    return {m['ref']: g[0]['ref'] for g in groups for m in g[1:]}


def build(region, rows, as_of, min_confidence, decisions=(), brand_hosts=None, reviews=()):
    """rows: {source: [row]}; brand_hosts: {host: {brand, national, here}} from AllThePlaces;
    reviews: rows of the review cut, kept out of rows so they never become members (D27).
    Returns (places, audit, stats, namer)."""
    C.retag(rows)
    # AllThePlaces' bike-share feeds (GBFS) list every dockless parking zone as a station: 17,000 in
    # Paris (21 Dec). City-bike stations come from OSM only (D26).
    feeds = [r for r in rows.get('atp', []) if C.search_only(r['tags'])]
    if feeds:
        rows['atp'] = [r for r in rows['atp'] if not C.search_only(r['tags'])]
    stale_decisions = []
    # Name statistics from the sources that place venues; the company register would swamp them.
    allrows = [r for k, rs in rows.items() if k not in ('ch', 'cro') for r in rs if r.get('name')]
    address_country(region.get('country'))
    namer = Namer(allrows, region.get('locality_words', ()))
    stats = collections.defaultdict(dict)
    osm = [r for r in rows.get('osm', []) if not r['extra'].get('lifecycle')]
    closed_osm = [r for r in rows.get('osm', []) if r['extra'].get('lifecycle')]

    dup = osm_duplicates(namer, osm)
    places = {}
    for r in osm:
        if r['ref'] not in dup:
            places[r['ref']] = Place(r)
    by_member = {p.id: p for p in places.values()}
    for area, node in dup.items():
        area_row = next(r for r in osm if r['ref'] == area)
        node_row = next(r for r in osm if r['ref'] == node)
        places[node].add(area_row, 'osm-duplicate', hav(area_row['lat'], area_row['lon'], node_row['lat'], node_row['lon']))
        by_member[area] = places[node]
    stats['osm'] = dict(rows=len(rows.get('osm', [])), lifecycle=len(closed_osm), duplicates_merged=len(dup))
    if feeds:
        stats['atp_bike_feeds_dropped'] = len(feeds)

    audit = []
    held_low = []
    dropped = collections.Counter()
    kept_overture = []
    for r in rows.get('overture', []):
        why = overture_contributor(r, region.get('country'))
        if why:
            dropped[why] += 1
            audit.append(dict(ref=r['ref'], name=r['name'], reason=why, lat=r['lat'], lon=r['lon']))
        else:
            kept_overture.append(r)
    rows = dict(rows, overture=kept_overture)
    for source in ('atp', 'chain', 'overture'):
        src = [r for r in rows.get(source, []) if r.get('name') and r['lat'] is not None]
        links, props = match(namer, [cand(r) for r in src], [p.anchor_cand() for p in places.values()], proposals=True)
        rules = collections.Counter()
        new = held = dups = 0
        fresh = []
        for r in src:
            hit = links.get(r['ref'])
            if hit:
                rule, y, d = hit
                places[y['ref']].add(r, rule, d)
                rules[rule] += 1
                continue
            if r['ref'] in props:
                # Matches a place another row of this source already took: a duplicate listing.
                rule, y, d = props[r['ref']]
                places[y['ref']].add(r, 'duplicate-' + rule, d)
                dups += 1
                continue
            if r['extra'].get('match_only'):
                # A chain-list row Fresh held for review (no sure category): it adds to a place it matches only.
                audit.append(dict(ref=r['ref'], name=r['name'], reason='chain_match_only_unmatched', lat=r['lat'], lon=r['lon']))
                held += 1
                continue
            if source == 'overture':
                conf = r['extra'].get('confidence') or 0
                status = (r['extra'].get('operating_status') or '').lower()
                reason = ('overture_unmatched_below_gate' if conf < min_confidence
                          else 'overture_closed' if status in ('closed', 'permanently_closed', 'temporarily_closed')
                          else None if C.is_venue(r['tags']) else 'overture_only_not_a_venue_category')
                if reason:
                    audit.append(dict(ref=r['ref'], name=r['name'], reason=reason, confidence=conf,
                                      category=r['extra'].get('category'), lat=r['lat'], lon=r['lon']))
                    if reason == 'overture_unmatched_below_gate':
                        held_low.append(r)
                    held += 1
                    continue
            fresh.append(r)
        # A second listing of a venue this source already listed: the same unique, non-brand
        # name as a nearby place holding a row of this source ('Akropolis Westcliff', 437 m).
        keyed = collections.defaultdict(list)
        for p in places.values():
            for k in {namer.key(m['name']) for m in p.members if m.get('name')}:
                keyed[k].append(p)
        kept = []
        for r in fresh:
            k = namer.key(r['name'])
            twins = [] if len(k) < 5 or namer.is_brand(r['name']) or \
                sum(namer.idf(t) for t in namer.toks(r['name'])) < INFO_MIN else \
                [p for p in keyed.get(k, ()) if hav(r['lat'], r['lon'], *p.position_ll()) <= SECOND_LISTING_M]
            if len(twins) == 1 and any(m['source'] == source for m in twins[0].members):
                p = twins[0]
                p.add(r, 'duplicate-second-listing', hav(r['lat'], r['lon'], *p.position_ll()))
                dups += 1
                continue
            kept.append(r)
        fresh = kept
        # New places from one source, de-duplicated among themselves, most trusted row first.
        made = Grid([])
        for r in sorted(fresh, key=lambda r: -(r['extra'].get('confidence') or 1)):
            c = cand(r)
            best = None
            for y, d in made.near(c['lat'], c['lon'], 250):
                rule = decide(namer, c, y, d)
                if rule and (best is None or d < best[2]):
                    best = (rule, y, d)
            if best:
                places[best[1]['ref']].add(r, 'duplicate-' + best[0], best[2])
                dups += 1
                continue
            places[r['ref']] = Place(r)
            made.add(dict(c, ref=r['ref']))
            new += 1
        stats[source] = dict(rows=len(src), linked=sum(rules.values()), rules=dict(rules), new_places=new,
                             duplicates_attached=dups, held=held)
        if source == 'overture':
            stats[source]['contributors_dropped'] = dict(dropped)

    # FSA: evidence only. Exact OSM fhrs:id first, then the matcher for the rest.
    halo = grow(region['bbox'], region.get('halo_m', 0))
    fsa_all = [r for r in rows.get('fsa', []) if r['extra'].get('in_scope', True)]
    fsa = [r for r in fsa_all if r['lat'] is None or inside(halo, r['lat'], r['lon'])]
    fsa_by_id = {r['ref'][4:]: r for r in fsa}
    exact = by_decision = 0
    linked_fsa = set()
    member_place = {m['ref']: p for p in places.values() for m in p.members}
    fsa_refs = {r['ref']: r for r in fsa_all}
    for d in (d for d in decisions if 'link' in d):
        a, b = d['link']
        place, r = member_place.get(a), fsa_refs.get(b)
        if place and r and b not in linked_fsa:
            place.add(r, 'decision', -1)
            linked_fsa.add(b)
            by_decision += 1
        else:
            stale_decisions.append(dict(d, why_not_applied='ref missing or already linked'))
    for p in list(places.values()):
        for m in p.members:
            fid = m['source'] == 'osm' and m['extra'].get('fhrs_id')
            r = fid and fsa_by_id.get(str(fid).strip())
            if r and r['ref'] not in linked_fsa and namer.compare(r['name'], m['name'])[0]:
                p.add(r, 'fhrs-id', hav(r['lat'], r['lon'], m['lat'], m['lon']) if r['lat'] else -1)
                linked_fsa.add(r['ref'])
                exact += 1
    if fsa_all:
        registered = {r['ref'][4:] for r in rows.get('fsa', [])}
        for p in places.values():
            for m in p.members:
                fid = m['source'] == 'osm' and str(m['extra'].get('fhrs_id') or '').strip()
                if fid and fid.isdigit() and fid not in registered and inside(halo, m['lat'], m['lon']):
                    m['extra']['fhrs_delisted'] = fid
    rest = [r for r in fsa if r['ref'] not in linked_fsa and r['lat'] is not None]
    links = match(namer, [cand(r) for r in rest], [p.anchor_cand() for p in places.values()])
    rules = collections.Counter()
    unmatched = [r for r in rest if r['ref'] not in links]
    for r in rest:
        hit = links.get(r['ref'])
        if hit:
            rule, y, d = hit
            places[y['ref']].add(r, rule, d)
            rules[rule] += 1
    # A low-confidence Overture listing confirmed by a same-name registration on the spot
    # becomes a place. The pin is Overture's; the register still never places one.
    corroborated = match(namer, [cand(r) for r in unmatched], [cand(r) for r in held_low], radius=CORROBORATE_M)
    by_ref = {r['ref']: r for r in held_low}
    used = set()
    for r in unmatched:
        hit = corroborated.get(r['ref'])
        if hit and hit[0] in ('equal', 'contained', 'same-address'):
            o = by_ref[hit[1]['ref']]
            places[o['ref']] = Place(o)
            places[o['ref']].add(r, 'corroborated-' + hit[0], hit[2])
            used |= {r['ref'], o['ref']}
            continue
        audit.append(dict(ref=r['ref'], name=r['name'], reason='fsa_unmatched', lat=r['lat'], lon=r['lon'],
                          business_type=r['extra'].get('business_type')))
    audit[:] = [x for x in audit if x['ref'] not in used]
    stats['fsa'] = dict(rows=len(rows.get('fsa', [])), in_scope=len(fsa_all), in_area=len(fsa), linked_by_fhrs_id=exact,
                        corroborated_overture=len(used) // 2,
                        linked_by_decision=by_decision,
                        linked_by_matcher=sum(rules.values()), rules=dict(rules),
                        no_coordinates=sum(1 for r in fsa if r['lat'] is None))

    # Registers with exact positions, in the food register's role: Helsinki's Service Map (D23) and
    # France's Alim'confiance inspections (D24). Each confirms the places it matches, and a
    # low-confidence Overture listing of the same venue on the spot; it never places one alone.
    for source in ('servicemap', 'alimconfiance'):
        reg = [r for r in rows.get(source, []) if r.get('name') and r['lat'] is not None and inside(halo, r['lat'], r['lon'])]
        if not reg:
            continue
        links = match(namer, [cand(r) for r in reg], [p.anchor_cand() for p in places.values()])
        rules = collections.Counter()
        unmatched = []
        for r in reg:
            hit = links.get(r['ref'])
            if hit:
                rule, y, d = hit
                places[y['ref']].add(r, rule, d)
                rules[rule] += 1
            else:
                unmatched.append(r)
        low = [o for o in held_low if o['ref'] not in used]
        corroborated = match(namer, [cand(r) for r in unmatched], [cand(o) for o in low], radius=CORROBORATE_M)
        by_ref = {o['ref']: o for o in low}
        made = set()
        for r in unmatched:
            hit = corroborated.get(r['ref'])
            if hit and hit[0] in ('equal', 'contained', 'same-address') and hit[1]['ref'] not in made:
                o = by_ref[hit[1]['ref']]
                places[o['ref']] = Place(o)
                places[o['ref']].add(r, 'corroborated-' + hit[0], hit[2])
                made |= {r['ref'], o['ref']}
                continue
            audit.append(dict(ref=r['ref'], name=r['name'], reason=f'{source}_unmatched', lat=r['lat'], lon=r['lon'],
                              category=next(iter(v for k, v in r['tags'].items() if k != 'name'), None)))
        used |= made
        audit[:] = [x for x in audit if x['ref'] not in made]
        stats[source] = dict(rows=len(rows.get(source, [])), in_area=len(reg), linked=sum(rules.values()),
                             rules=dict(rules), corroborated_overture=len(made) // 2,
                             unmatched=len(unmatched) - len(made) // 2)

    # Website crawl results attach to the place they were crawled for, else by website.
    by_site = {}
    for p in places.values():
        w = p.fields().get('website')
        if w:
            by_site.setdefault(site_key(w['value']), p)
    attached = collections.Counter()
    for r in rows.get('site', []):
        p = next((places[i] for i in r['extra'].get('place_ids') or () if i in places), None)
        how = 'site-by-id'
        if p is None:
            p, how = by_site.get(site_key(r['extra'].get('url'))), 'site-by-website'
        if p is None:
            attached['unplaced'] += 1
            continue
        p.add(r, how, 0.0)
        attached[how] += 1
    if rows.get('site'):
        stats['site'] = dict(rows=len(rows['site']), **attached)

    confirmed, hidden, stale = user_decisions(places, decisions)
    stale_decisions += stale
    unlisted = brand_unlisted(namer, places, brand_hosts or {})
    if brand_hosts is not None:
        stats['brand_unlisted'] = dict(hosts=len(brand_hosts), places=len(unlisted))
    premises = {}
    for source in ('ch', 'cro'):
        if rows.get(source):
            found, stats[source] = company_premises(namer, places, rows[source])
            premises.update(found)
    enriched = {}
    if reviews:
        enriched, stats['reviews'] = review_enrichment(namer, places, reviews)
    in_area = area_test(region)
    out = []
    for p in places.values():
        pos = p.position()
        extra = [x[p.id] for x in (unlisted, premises) if p.id in x] + confirmed.get(p.id, [])
        ev = evidence.assess(p.members, as_of, extra=extra)
        if p.id in hidden:
            ev = dict(ev, status='hidden', hidden_by=hidden[p.id])
        elif ev['status'] == 'open' and C.search_only(p.tags()):
            ev = dict(ev, status='unknown', search_only='city_bikes')
        out.append(dict(
            id=p.id, name=p.fields().get('name', {}).get('value'), position=pos,
            in_region=in_area(pos['lat'], pos['lon']),
            sources=sorted({m['source'] for m in p.members}), refs=[m['ref'] for m in p.members],
            links=p.links, fields=p.fields(), tags=p.tags(), **ev,
            member_names=sorted({m['name'] for m in p.members if m.get('name')}),
            member_addresses=sorted({m['address'] for m in p.members if m.get('address')}),
            positions=[dict(ref=m['ref'], source=m['source'], precision=m['precision'], lat=m['lat'], lon=m['lon'])
                       for m in p.pinned()],
            **site_links(p),
            **({'enrichment': enriched[p.id]} if p.id in enriched else {}),
        ))
    for r in closed_osm:
        audit.append(dict(ref=r['ref'], name=r['name'], reason='osm_lifecycle', lifecycle=r['extra']['lifecycle'],
                          lat=r['lat'], lon=r['lon']))
    stats['decisions'] = dict(given=len(decisions), applied=by_decision, confirmed=len(confirmed), hidden=len(hidden),
                              not_applied=len(stale_decisions), not_applied_list=stale_decisions[:50])
    return out, audit, dict(stats), namer


# The review cut's amenities as the keys both apps read (Fresh's 'feat_' names), with the OSM tag
# that, when present, says the same thing better (D6: the cut only fills gaps).
AMENITIES = (('wheelchair_accessible', 'feat_wheelchair', 'wheelchair'), ('dog_friendly', 'feat_dog', 'dog'),
             ('playgrounds', 'feat_play', 'playground'), ('live_music', 'feat_music', 'live_music'),
             ('outdoor_seating', 'feat_outdoor', 'outdoor_seating'), ('highchairs_available', 'feat_highchair', 'highchair'),
             ('reservations', 'feat_reservations', 'reservation'), ('serves_alcohol', 'feat_alcohol', 'drink:alcohol'),
             ('full_bar', 'feat_alcohol', 'drink:alcohol'), ('wine_and_beer', 'feat_alcohol', 'drink:alcohol'))
PARKING = {'parking_available', 'street_parking', 'free_off_street_parking', 'validated_parking', 'valet_parking'}
DIETS = (('vegetarian', 'vegetarian_friendly'), ('vegan', 'vegan_options'), ('gluten_free', 'gluten_free'),
         ('halal', 'halal'), ('kosher', 'kosher'))
# Both apps turn the Wilson bound x100 into a badge at 90, 80 and 65 (D7); the cut keeps only the
# badge, so its threshold is what they get, never a share of reviews.
BADGE_SCORE = {'highly_recommended': 90, 'recommended': 80, 'okay': 65}


def gap_fill(p, cut):
    """Fresh's enrichment shape from one cut row, each field only where the place lacks it (D6)."""
    t, f = p.tags(), p.fields()
    data = {}
    if cut.get('cuisines') and not t.get('cuisine'):
        data['cuisines'] = ', '.join(cut['cuisines'])
    for diet, key in DIETS:
        if diet in (cut.get('diets') or []) and not t.get(f'diet:{diet}'):
            data[key] = 'Y'
    have = set(cut.get('amenities') or [])
    for slug, key, osm in AMENITIES:
        if slug in have and not t.get(osm):
            data[key] = True
    if have & PARKING and not t.get('parking'):
        data['feat_parking'] = True
    for key in ('meals', 'kinds', 'keywords'):
        if cut.get(key):
            data[key] = ', '.join(cut[key])
    if cut.get('price_level'):
        data['price_level'] = cut['price_level']
    if cut.get('hours_json') and not f.get('opening_hours'):
        data['original_open_hours'] = cut['hours_json']
    scores = {'wilson': BADGE_SCORE[cut['badge']]} if cut.get('badge') in BADGE_SCORE else {}
    if not data and not scores:
        return None
    return dict(source='review_cut', data=data, scores=scores)


def review_enrichment(namer, places, reviews):
    """{place_id: enrichment}, and stats. Each cut row links to one place by the same rules as the
    registers; a place that two different rows link to gets neither (Fresh's rule). Rows never become
    members: no evidence, names, fields or positions come from the cut."""
    import json
    # Every row's best place before the 1:1 step, so two different rows wanting one place are seen.
    # Food places only: the dump is restaurants, cafés, bars and food shops, and a yoga studio or a
    # hotel sharing a name with one is not it (Southend, 22 Dec).
    food = [p.anchor_cand() for p in places.values() if C.kind(p.tags()) == 'food']
    links, prop = match(namer, [cand(r) for r in reviews], food, proposals=True)
    by_place, rules = collections.defaultdict(list), collections.Counter()
    for r in reviews:
        hit = prop.get(r['ref'])
        if hit:
            by_place[hit[1]['ref']].append(r)
        if r['ref'] in links:
            rules[links[r['ref']][0]] += 1
    out, ambiguous = {}, 0
    for pid, rs in by_place.items():
        if len({json.dumps(r['extra']['cut'], sort_keys=True, default=str) for r in rs}) > 1:
            ambiguous += 1
            continue
        e = gap_fill(places[pid], rs[0]['extra']['cut'])
        if e:
            out[pid] = e
    badges = collections.Counter(e['scores'].get('wilson') for e in out.values() if e['scores'])
    return out, dict(rows=len(reviews), linked=sum(rules.values()), rules=dict(rules), places=len(out),
                     ambiguous=ambiguous, badges={str(k): v for k, v in sorted(badges.items())})


def overture_contributor(r, country):
    """Why an Overture row is left out entirely, by the company Overture took it from, or None."""
    ds = {str(d).lower() for d in r['extra'].get('datasets') or []}
    if country == 'GB' and 'microsoft' in ds and not MICROSOFT_KEEP.search(r.get('name') or ''):
        return 'overture_microsoft_uk'
    return next(('overture_' + d for d in OVERTURE_DROP if d in ds), None)


def user_decisions(places, decisions):
    """The user's 'exists' and 'hide' decisions, by place. A decision whose ref no longer exists is listed, not forced."""
    member_place = {m['ref']: p for p in places.values() for m in p.members}
    confirmed, hidden, stale = collections.defaultdict(list), {}, []
    for d in decisions:
        ref = d.get('exists') or d.get('hide')
        if not ref:
            continue
        p = member_place.get(ref)
        if p is None:
            stale.append(dict(d, why_not_applied='ref missing'))
        elif 'exists' in d:
            confirmed[p.id].append(dict(source='user', ref=ref, kind='confirmed', date=str(d.get('date') or ''),
                                        weight=0.9, note=d.get('source')))
        elif any(m['source'] in ('atp', 'chain') for m in p.members):
            stale.append(dict(d, why_not_applied='now merged with the brand\'s own branch'))
        else:
            hidden[p.id] = d.get('source')
    return dict(confirmed), hidden, stale


LEGAL_FORM = re.compile(r'\b(ltd|limited|plc|llp|cic|lp|dac|clg|teoranta|teo)\b\.?', re.I)


def company_premises(namer, places, companies):
    """Fresh's 'supported_active_company_premises' (DECISIONS D15): {place_id: evidence item}, and stats.

    An active company whose registered office is the place's own premises (same postcode, same number and
    street) and whose name matches it. One company to one place only. A place that rests on nothing but a
    BrightQuery listing is skipped: BrightQuery's listings come from company records, so the register
    would only repeat it (D14)."""
    by_pc = collections.defaultdict(list)
    for c in companies:
        if c['extra'].get('postcode_key') and c['extra'].get('premises'):
            by_pc[c['extra']['postcode_key']].append(c)
    proposals, uses = {}, collections.defaultdict(set)
    for p in places.values():
        f = p.fields()
        if ADDRESS_COUNTRY['country'] == 'IE':
            # In Ireland an Eircode is one address: the same Eircode is the same premises (D25).
            code = eircode((f.get('postcode') or {}).get('value')) or eircode((f.get('address') or {}).get('value'))
            pc, at = (code.replace(' ', ''), 'eircode') if code else (None, None)
        else:
            pc = postcode((f.get('postcode') or {}).get('value') or '')
            at = addr_key((f.get('address') or {}).get('value'), *(m.get('address') for m in p.members))
        if not pc or not at:
            continue
        hits = [c for c in by_pc.get(pc, ()) if c['extra']['premises'] == at
                and namer.compare(p.fields().get('name', {}).get('value'), LEGAL_FORM.sub(' ', c['name']))[0] in ('equal', 'contained')]
        if hits:
            proposals[p.id] = hits
            for c in hits:
                uses[c['ref']].add(p.id)
    out, st = {}, collections.Counter()
    for pid, hits in proposals.items():
        if len(hits) != 1 or len(uses[hits[0]['ref']]) != 1:
            st['ambiguous'] += 1
            continue
        if brightquery_only(places[pid]):
            st['brightquery_only'] += 1
            continue
        c = hits[0]
        out[pid] = dict(source=c['source'], ref=c['ref'], kind='company_premises', date=c['source_date'], weight=0.6,
                        company=c['name'])
    return out, dict(rows=len(companies), with_premises=sum(len(v) for v in by_pc.values()), places=len(out), **st)


def brightquery_only(p):
    rest = [m for m in p.members if m['source'] != 'site']
    return bool(rest) and all(m['source'] == 'overture' and evidence.contributors(m['extra']) == {'brightquery'}
                              for m in rest)


def brand_unlisted(namer, places, hosts):
    """{place id: evidence} for places that link a chain's website but aren't on the chain's own branch list.

    The brand lists its branches (AllThePlaces); a branch it doesn't list here is closed,
    or a second listing of a branch that is. Either way it shouldn't stand as its own pin.
    Places OSM maps are left alone: some chains' lists are partial (New Look: 19 shops)."""
    from builder.sources.atp import host_candidates
    out = {}
    for p in places.values():
        if any(m['source'] in ('atp', 'chain', 'osm') for m in p.members):
            continue
        f = p.fields()
        hit = next((dict(hosts[h], host=h) for h in host_candidates((f.get('website') or {}).get('value')) if h in hosts), None)
        name = (f.get('name') or {}).get('value') or ''
        if hit and namer.compare(name, hit['brand'])[0] in ('equal', 'contained'):
            out[p.id] = dict(source='atp', ref='atp-host:' + hit['host'], kind='brand_unlisted', date=None, weight=0.0,
                             note=f"{hit['brand']}: {hit['national']} branches listed nationally, {hit['here']} in the area")
    return out


def site_key(url):
    """A website without scheme, www. or trailing slash, for joining crawl results."""
    u = (url or '').strip().lower().split('#')[0]
    for pre in ('https://', 'http://'):
        u = u[len(pre):] if u.startswith(pre) else u
    return (u[4:] if u.startswith('www.') else u).rstrip('/')


def site_links(p):
    """Menu links and social profiles the venue's own site publishes."""
    socials, menu = [], []
    for m in p.members:
        if m['source'] != 'site' or not m['extra'].get('fetch_ok') or m['extra'].get('dead'):
            continue
        socials += [dict(kind=k, url=u) for k, u in sorted((m['extra'].get('socials') or {}).items())]
        menu += m['extra'].get('menu') or []
    return dict(socials=socials, menu=list(dict.fromkeys(menu))[:3]) if socials or menu else {}


def place_cand(p):
    """A built place as a match target."""
    f = {k: v['value'] for k, v in p['fields'].items()}
    return dict(ref=p['id'], name=p['name'], brand=f.get('brand'), lat=p['position']['lat'], lon=p['position']['lon'],
                pc=postcode(f.get('postcode')) or postcode(f.get('address')), addr=addr_key(f.get('address')),
                veto=vetoed(p['tags']), host=C.host(p['tags']), kind=C.kind(p['tags']), bike=C.search_only(p['tags']))


def answer_key(namer, rows, places):
    """Score the matcher alone (no fhrs:id) on OSM's fhrs:id links (PLAN 5.4)."""
    fsa = {r['ref'][4:]: r for r in rows.get('fsa', []) if r['lat'] is not None}
    osm = [r for r in rows.get('osm', []) if not r['extra'].get('lifecycle')]
    key, stale = {}, []
    for r in osm:
        fid = str(r['extra'].get('fhrs_id') or '').strip()
        if not fid:
            continue
        if fid in fsa:
            key[fsa[fid]['ref']] = r['ref']
        else:
            stale.append(dict(osm=r['ref'], name=r['name'], fhrs_id=fid))
    # Matched against places, not raw rows: landing on the merged duplicate of the right venue is right.
    refs = {p['id']: set(p['refs']) for p in places}
    links = match(namer, [cand(fsa[k[4:]]) for k in key], [place_cand(p) for p in places])
    found = sum(1 for f, o in key.items() if links.get(f) and o in refs[links[f][1]['ref']])
    wrong = [dict(fsa=f, fsa_name=fsa[f[4:]]['name'], expected=o, got=links[f][1]['ref'], got_name=links[f][1]['name'],
                  rule=links[f][0], metres=round(links[f][2], 1))
             for f, o in key.items() if links.get(f) and o not in refs[links[f][1]['ref']]]
    missed = [dict(fsa=f, fsa_name=fsa[f[4:]]['name'], expected=o) for f, o in key.items() if not links.get(f)]
    # A key pair whose names share nothing is likely a stale or reused id, not a matcher miss.
    names = {r['ref']: r['name'] for r in osm}
    unrelated = [m for m in missed if not namer.compare(m['fsa_name'], names[m['expected']])[0]]
    place_of = {r: p for p in places for r in p['refs']}
    for w in wrong:
        w['expected_name'] = names[w['expected']]
        w['cause'] = wrong_cause(namer, w, place_of.get(w['expected']))
    return dict(pairs=len(key), found=found, wrong=len(wrong), missed=len(missed),
                missed_names_unrelated=len(unrelated),
                wrong_by_cause=dict(collections.Counter(w['cause'] for w in wrong)),
                recall=round(found / len(key), 4) if key else None,
                precision=round(found / (found + len(wrong)), 4) if found + len(wrong) else None,
                stale_ids=len(stale), wrong_examples=wrong[:40], missed_examples=missed[:40], stale_examples=stale[:40])


def wrong_cause(namer, w, expected_place):
    """Why a link missed the key: 'key' when OSM's register id sits on a venue of another name (the
    key's error, like missed_names_unrelated); 'duplicate' when the link landed on a second place of
    the expected venue (two pins for one venue); else 'matcher'."""
    if not namer.compare(w['fsa_name'], w['expected_name'])[0]:
        return 'key'
    if expected_place and namer.compare(expected_place['name'], w['got_name'])[0] == 'equal':
        return 'duplicate'
    return 'matcher'


def name_index(places):
    idx = collections.defaultdict(list)
    for p in places:
        idx[fold(p['name'] or '')].append(p)
    return idx
