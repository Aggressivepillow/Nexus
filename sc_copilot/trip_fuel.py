"""Tank-specific direct trip samples. No inference from live or stale HUD values."""
from math import ceil

TANKS = ('Hydrogen', 'Quantum')


def parse_usage(text):
    value = text.strip()
    if not value:
        return None
    if not value.isascii() or not value.isdecimal() or len(value) > 3 or int(value) > 100:
        raise ValueError('Use whole percentage points from 0 to 100, or leave unknown readings blank.')
    return int(value)


def round_trips(data):
    routes = {}
    for a,b in data:
        if a >= b or (b,a) not in data:
            continue
        totals = {}
        for tank in TANKS:
            out, back = (data[key].get(tank, (None, 0))[0] for key in ((a,b),(b,a)))
            if out is not None and back is not None:
                totals[tank] = out + back
        if len(totals) == len(TANKS):
            routes[a,b] = totals
    return routes


def forecast(burn, settings):
    cost, issues, details, ranges = 0, [], [], []
    for tank in TANKS:
        available, reserve, full_cost = settings[tank]
        used = burn[tank]
        required = ceil(used + reserve)
        cost += used * full_cost / 100
        if used:
            ranges.append(int(max(0, available-reserve) // used))
        if required > 100:
            issues.append(f'{tank} needs an en-route refuel or a shorter route')
        elif required > available:
            issues.append(f'Refuel {tank} to at least {required}%')
        details.append(f'{tank} {used:g}% used')
    reach = f'{min(ranges)} round trips before reserve' if ranges and not issues else (
        'Reserve unmet' if issues else 'Range unknown at reported precision')
    return round(cost), issues, ', '.join(details + [reach])
