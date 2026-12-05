HIDDEN_REASONS = ('stale-orphan', 'seafront-contradiction')
HOUR_FIELDS = (
    'opening_hours_osm',
    'atp_hours',
    'site_hours',
    'nhs_hours',
    'sm_hours',
    'ta_hours',
)


def is_hidden(p):
    return bool(p.get('position_hazard')) or p.get('unresolved_why') in HIDDEN_REASONS


def has_hours(p):
    return any(p.get(k) for k in HOUR_FIELDS)
