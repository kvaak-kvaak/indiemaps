"""Open/closed/unknown with dated evidence and an open_score (PLAN 5.1, stage 4).

Provisional weights. They are to be measured against Fresh's 104 Southend
presence labels before the map filter uses them (step 1 report).
"""
import datetime

from builder import categories as C

CLOSED_STATUS = {'closed', 'permanently_closed'}
OSM_TOUCHED_DAYS = 183
BRIGHTQUERY_WEIGHT = 0.0
# Doubts that keep a place off the map (search only) unless a survey or the brand's own list says it's there.
CAPS = {'register_delisted', 'website_says_closed', 'brand_unlisted'}


def age_days(date, as_of):
    try:
        return (as_of - datetime.date.fromisoformat(str(date)[:10])).days
    except (TypeError, ValueError):
        return None


def item(m, as_of):
    src, x, date = m['source'], m['extra'], m.get('source_date')
    age = age_days(date, as_of)
    if src == 'osm':
        if x.get('check_date') and (age_days(x['check_date'], as_of) or 9999) <= 730:
            return dict(source=src, ref=m['ref'], kind='surveyed', date=x['check_date'], weight=0.85)
        # The user's Fresh rule (7 Dec): OSM alone pins a place only if the feature was touched in the
        # last 6 months. Older edits still count, enough with any other evidence but not alone.
        weight = 0.35 if age is None or age > 730 else 0.6 if age <= OSM_TOUCHED_DAYS else 0.45
        if C.static(m.get('tags')):
            # D21 (12 Dec, was D16): stations, schools, parks, sights, toilets and the like don't close
            # like shops, and OSM deletes demolished ones.
            return dict(source=src, ref=m['ref'], kind='mapped_static', date=date, weight=0.6)
        return dict(source=src, ref=m['ref'], kind='mapped', date=date, weight=weight)
    if src == 'atp':
        return dict(source=src, ref=m['ref'], kind='listed_by_brand', date=date,
                    weight=0.9 if age is not None and age <= 60 else 0.6)
    if src == 'chain':
        # A chain's own list from a harvest (Finland: Fresh's, October 2026). It ages like AllThePlaces,
        # but nothing refreshes it yet, so past six months it no longer pins a place alone.
        weight = 0.9 if age is not None and age <= 60 else 0.6 if age is not None and age <= 180 else 0.45
        return dict(source=src, ref=m['ref'], kind='listed_by_brand', date=date, weight=weight)
    if src == 'overture':
        status = (x.get('operating_status') or '').lower()
        if status in CLOSED_STATUS:
            return dict(source=src, ref=m['ref'], kind='closed', date=date, weight=0.0)
        conf = float(x.get('confidence') or 0)
        if meta_exceptional(x):
            # Fresh's 'exceptional source confidence': a Meta listing above 0.99 goes on the map by itself.
            return dict(source=src, ref=m['ref'], kind='listed_exceptional', date=date, weight=0.6)
        if contributors(x) == {'brightquery'}:
            # The user's check (7 Dec, DECISIONS D14): some valid, some not, and the confidence shows no
            # pattern. So it counts for nothing: such a place is pinned only if other evidence would pin it
            # anyway, and otherwise stays searchable so the valid ones can still be found.
            return dict(source=src, ref=m['ref'], kind='listed', date=date, weight=BRIGHTQUERY_WEIGHT)
        return dict(source=src, ref=m['ref'], kind='listed', date=date, weight=round(0.5 * conf, 3))
    if src == 'site':
        if x.get('dead') or x.get('page_state') == 'parked':
            return dict(source=src, ref=m['ref'], kind='website_dead', date=date, weight=0.0)
        if not x.get('fetch_ok'):
            return None
        if x.get('closed_notice'):
            return dict(source=src, ref=m['ref'], kind='website_says_closed', date=date, weight=0.0)
        if x.get('v'):
            # A live site is evidence for this premises only when a page shows its own address:
            # national sites (wilko, Ford) and someone else's website name the business but not the branch.
            live = bool(x.get('address_match')) and not x.get('page_state')
        else:
            live = x.get('name_on_page') or x.get('identity_match')  # first crawl (6 Dec), until re-crawled
        if live:
            return dict(source=src, ref=m['ref'], kind='website_live', date=date, weight=0.45)
        return None
    if src == 'fsa':
        return dict(source=src, ref=m['ref'], kind='registered', date=date,
                    weight=0.6 if age is not None and age <= 1095 else 0.4)
    if src == 'servicemap':
        # On Helsinki's Service Map today (MyHelsinki, re-imported daily): like a recent inspection (D23).
        return dict(source=src, ref=m['ref'], kind='listed_by_city', date=date, weight=0.6)
    if src == 'alimconfiance':
        # An official food-safety inspection (France, D24): like the British food register.
        return dict(source=src, ref=m['ref'], kind='inspected', date=date,
                    weight=0.6 if age is not None and age <= 1095 else 0.4)
    return None


def contributors(x):
    """The companies Overture took a listing from, without Overture itself."""
    return {str(d).lower() for d in x.get('datasets') or []} - {'overture'}


def meta_exceptional(x):
    """Overture listed it from Meta, and Meta's own confidence (or Overture's) is above 0.99.

    Fresh's rule was Overture's or Meta's confidence above 0.99. Overture has since added BrightQuery
    (company records), which also scores above 0.99, so the rule now needs Meta among the sources."""
    ds = {str(d).lower() for d in x.get('datasets') or []}
    best = max(float(x.get('confidence') or 0), float(x.get('meta_confidence') or 0))
    return 'meta' in ds and best > 0.99


def assess(members, as_of, extra=()):
    """extra: place-level evidence items from assembly (brand_unlisted)."""
    ev = [e for e in (item(m, as_of) for m in members) if e] + list(extra)
    miss = 1.0
    for e in ev:
        if e['kind'] != 'closed':
            miss *= 1 - e['weight']
    score = round(1 - miss, 3)
    closed = [e for e in ev if e['kind'] == 'closed']
    newest_open = max((e['date'] or '' for e in ev if e['kind'] != 'closed' and e['weight'] >= 0.5), default='')
    delisted = [m['extra']['fhrs_delisted'] for m in members if m['extra'].get('fhrs_delisted')]
    if delisted:
        ev.append(dict(source='fsa', ref=f'fsa:{delisted[0]}', kind='register_delisted', date=None, weight=0.0))
    strong = any(e['kind'] in ('surveyed', 'listed_by_brand', 'confirmed') and e['weight'] >= 0.85 for e in ev)
    if closed and all((e['date'] or '') >= newest_open for e in closed):
        status = 'closed'
    elif any(e['kind'] in CAPS for e in ev) and not strong:
        status = 'unknown'
    elif score >= 0.6:
        status = 'open'
    else:
        status = 'unknown'
    decided = max((e for e in ev if e['kind'] != 'closed'), key=lambda e: e['weight'], default=None)
    return dict(status=status, open_score=score, evidence=ev,
                decided_by=dict(source=decided['source'], date=decided['date']) if decided and status == 'open' else None)
