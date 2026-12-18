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


COMMON_ITEMS = ('departure clearance', 'destination access', 'outbound fuel plan',
                'return fuel plan', 'equipment', 'supplies')
MISSION_ITEMS = {
    'Everyday flight': ('return route',),
    'Combat': ('weapons', 'ammunition', 'countermeasures', 'withdrawal route'),
    'Mining': ('mining tools', 'ore storage', 'refinery destination'),
    'Hauling': ('cargo capacity', 'secured freight', 'delivery deadline'),
    'Exploration': ('navigation equipment', 'alternate landing site'),
}


def selected_mission(store, mission=''):
    selected = mission or preset_name(store.limits)
    return selected if selected in MISSIONS else 'Everyday flight'


def checklist_items(mission):
    return COMMON_ITEMS + MISSION_ITEMS[mission]


class Checklists:
    """Session-only player confirmations. They are not sensor data or readiness clearance."""
    def __init__(self, history):
        self.history = history
        self.confirmed = {mission: set() for mission in MISSIONS}

    items = staticmethod(checklist_items)
    heading = 'checklist'
    complete = 'All preparation items reported complete. '

    def change(self, mission, item, checked):
        if item not in self.items(mission):
            return False
        if checked:
            self.confirmed[mission].add(item)
        else:
            self.confirmed[mission].discard(item)
        return True

    def reset(self, mission):
        self.confirmed[mission].clear()

    def summary(self, mission):
        items = self.items(mission)
        done = self.confirmed[mission]
        pending = [item for item in items if item not in done]
        return (f'{mission} {self.heading}: {len(done)} of {len(items)} player-confirmed. '
                + ('Pending: '+', '.join(pending)+'. ' if pending else self.complete)
                + 'Verify in game; confirmations do not establish current ship condition.')


def checklists_for(owner):
    state = getattr(owner, '_preflight_checklists', None)
    if state is None or state.history is not owner.hud_history:
        state = Checklists(owner.hud_history)
        owner._preflight_checklists = state
    return state


def checklist_command(owner, command, default_mission=''):
    action, (mission, item) = command
    mission = selected_mission(owner.manual_awareness, mission or default_mission)
    state = checklists_for(owner)
    if action == 'checklist-reset':
        state.reset(mission)
        return mission+' checklist reset. '+state.summary(mission)
    if action in ('checklist-confirm', 'checklist-unconfirm'):
        checked = action == 'checklist-confirm'
        if not state.change(mission, item, checked):
            return f'{item.capitalize()} is not part of the {mission} checklist. Nothing changed.'
        return f'{item.capitalize()} '+('confirmed by player. ' if checked else 'marked pending. ')+state.summary(mission)
    return state.summary(mission)


def parse_preflight(phrase):
    for mission in ('', *MISSIONS):
        target = (mission.lower()+' ' if mission else '')+'preflight'
        if phrase == 'report '+target+' checklist':
            return 'checklist-report', (mission, '')
        if phrase == 'reset '+target+' checklist':
            return 'checklist-reset', (mission, '')
        items = COMMON_ITEMS + tuple(item for group in MISSION_ITEMS.values() for item in group)
        for item in items:
            for verb in ('confirm', 'unconfirm'):
                if phrase == f'{verb} {target} {item}':
                    return 'checklist-'+verb, (mission, item)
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
    selected = selected_mission(store, mission)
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
