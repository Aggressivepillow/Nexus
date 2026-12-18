"""Local advice based on fresh reports and observed changes for the selected ship."""
from .hud_history import FIELDS
from .manual_awareness import LABELS

ACTIONS = {
    'environment_breathable': 'Check your suit seal, oxygen and return access immediately.',
    'shield_pct': 'Give shields time to recharge and check the gauge before re-engaging.',
    'hull_pct': 'Consider breaking off and finding a repair facility before continuing.',
    'hydrogen_fuel_pct': 'Limit unnecessary thrust and check refueling options before the next leg.',
    'quantum_fuel_pct': 'Compare the next jump cost with your reserve and check refueling options.',
}


def recommend(store, history, now):
    fresh = store.fresh(now)
    warnings = store.warnings(now)
    if warnings:
        _, field, level, _ = warnings[0]
        value, age = fresh[field]
        if level == 'nonbreathable':
            reason = 'Atmosphere reported non-breathable.'
        elif level == 'forecast':
            reason = f'{LABELS[field]} could reach your {store.limits[field]}% warning level if the decline continues.'
        else:
            reason = f'{LABELS[field]} reported at {value:g}% ({level}).'
        return f'{ACTIONS[field]} {reason} Reported {int(age)} seconds ago.'

    gauges = [key for key in FIELDS if key in fresh]
    if not gauges:
        return 'Confirm shield, hull and fuel readings for flight advice. Saved reviews cannot establish current conditions.'

    groups = history.session_drops()
    concerns = []
    for key in gauges:
        value, age = fresh[key]
        margin = value - store.limits[key]
        drops = [drop for group in groups for drop in group[FIELDS.index(key)]][-10:]
        hits = sum(drop >= margin for drop in drops)
        if len(drops) >= 3 and hits >= 2:
            concerns.append((hits/len(drops), -margin, key, hits, len(drops)))
    if concerns:
        _, _, field, hits, count = max(concerns)
        value, age = fresh[field]
        limit = store.limits[field]
        return (f'{ACTIONS[field]} {LABELS[field]} was {value:g}% {int(age)} seconds ago. '
                f'In {hits} of the last {count} comparable review pairs, the drop was large enough '
                f'to reach your {limit}% limit from that reading. Review intervals vary.')

    missing = [LABELS[key].lower() for key in FIELDS if key not in fresh]
    if missing:
        return 'Update these missing or expired readings before the next leg — '+', '.join(missing)+'.'
    field = min(gauges, key=lambda key: fresh[key][0]-store.limits[key])
    value, age = fresh[field]
    return (f'Recheck {LABELS[field].lower()} before the next leg. It has the smallest margin '
            f'at {value:g}% against your {store.limits[field]}% warning level. Reported {int(age)} seconds ago.')
