"""Departure review based only on current player reports and configured limits."""
from .manual_awareness import LABELS
from .warning_presets import preset_name

MISSIONS = {
    'Everyday flight': 'Check departure clearance, destination access and a return route.',
    'Combat': 'Check weapons, ammunition, countermeasures and a withdrawal route.',
    'Mining': 'Verify mining tools, free ore storage and a refinery destination.',
    'Hauling': 'Check cargo capacity, secured freight, delivery access and deadlines.',
    'Exploration': 'Verify navigation equipment, an alternate landing site and return fuel.',
}


def parse_preflight(phrase):
    for prefix in ('run ', 'report ', ''):
        if phrase in (prefix+'preflight', prefix+'preflight check', prefix+'preflight checks'):
            return 'preflight', ''
        for mission in MISSIONS:
            if phrase in (prefix+mission.lower()+' preflight', prefix+'preflight for '+mission.lower()):
                return 'preflight', mission
    return None


def review(store, now, mission=''):
    fresh = store.fresh(now)
    warnings = store.warnings(now)
    selected = mission or preset_name(store.limits)
    if selected not in MISSIONS:
        selected = 'Everyday flight'
    missing = [label for key,label in LABELS.items() if key not in fresh]
    if warnings:
        state = 'Review warnings before departure.'
    elif missing:
        state = 'Preflight incomplete.'
    else:
        state = 'Reported gauges above limits. Verify the route and equipment in game.'
    lines = [f'{selected} preflight. {state}']
    if warnings:
        lines.append(store.message(warnings[0],now))
        if len(warnings)>1:
            lines.append('Also check '+', '.join(LABELS[w[1]] for w in warnings[1:])+'.')
    if missing:
        lines.append('Unknown or expired — '+', '.join(missing)+'.')
    for key, limit in store.limits.items():
        if key not in fresh:
            continue
        value = fresh[key][0]
        margin = value-limit
        difference = (f'{abs(margin):g} percentage points '+('above' if margin>0 else 'below')) if margin else 'at'
        lines.append(f'{LABELS[key]} {value:g}%, {difference} the {limit}% warning level.')
    lines.append('Check outbound and return fuel costs against both reserves. '+MISSIONS[selected])
    return ' '.join(lines)
