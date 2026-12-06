"""Open/closed/unknown with dated evidence and an open_score (PLAN 5.1, stage 4).

Provisional weights. They are to be measured against Fresh's 104 Southend
presence labels before the map filter uses them (step 1 report).
"""
import datetime

CLOSED_STATUS = {'closed', 'permanently_closed'}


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
        return dict(source=src, ref=m['ref'], kind='mapped', date=date,
                    weight=0.6 if age is not None and age <= 730 else 0.35)
    if src == 'atp':
        return dict(source=src, ref=m['ref'], kind='listed_by_brand', date=date,
                    weight=0.9 if age is not None and age <= 60 else 0.6)
    if src == 'overture':
        status = (x.get('operating_status') or '').lower()
        if status in CLOSED_STATUS:
            return dict(source=src, ref=m['ref'], kind='closed', date=date, weight=0.0)
        conf = float(x.get('confidence') or 0)
        return dict(source=src, ref=m['ref'], kind='listed', date=date, weight=round(0.5 * conf, 3))
    if src == 'site':
        if x.get('dead'):
            return dict(source=src, ref=m['ref'], kind='website_dead', date=date, weight=0.0)
        if x.get('fetch_ok') and (x.get('name_on_page') or x.get('identity_match')):
            return dict(source=src, ref=m['ref'], kind='website_live', date=date, weight=0.45)
        return None
    if src == 'fsa':
        return dict(source=src, ref=m['ref'], kind='registered', date=date,
                    weight=0.6 if age is not None and age <= 1095 else 0.4)
    return None


def assess(members, as_of):
    ev = [e for e in (item(m, as_of) for m in members) if e]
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
    strong = any(e['kind'] in ('surveyed', 'listed_by_brand') and e['weight'] >= 0.85 for e in ev)
    if closed and all((e['date'] or '') >= newest_open for e in closed):
        status = 'closed'
    elif delisted and not strong:
        status = 'unknown'
    elif score >= 0.6:
        status = 'open'
    else:
        status = 'unknown'
    decided = max((e for e in ev if e['kind'] != 'closed'), key=lambda e: e['weight'], default=None)
    return dict(status=status, open_score=score, evidence=ev,
                decided_by=dict(source=decided['source'], date=decided['date']) if decided and status == 'open' else None)
