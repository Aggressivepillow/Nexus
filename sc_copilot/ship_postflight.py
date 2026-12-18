"""Player-confirmed turnaround tasks, separate from preflight and live reports."""
from .ship_preflight import Checklists, MISSIONS, selected_mission
from .manual_awareness import LABELS

COMMON_ITEMS = ('damage inspection', 'repairs', 'hydrogen refuel', 'quantum refuel',
                'restock supplies', 'cargo disposition', 'next mission preparation')
MISSION_ITEMS = {
    'Everyday flight': ('parking and storage',),
    'Combat': ('ammunition restock', 'countermeasure restock', 'weapon inspection'),
    'Mining': ('ore unloading', 'refinery processing', 'mining tool inspection'),
    'Hauling': ('cargo unloading', 'delivery verification', 'freight documentation'),
    'Exploration': ('survey records', 'navigation equipment inspection'),
}


def checklist_items(mission):
    return COMMON_ITEMS + MISSION_ITEMS[mission]


class PostflightChecklists(Checklists):
    items = staticmethod(checklist_items)
    heading = 'postflight checklist'
    complete = 'All turnaround items reviewed by player. '


def checklists_for(owner):
    state = getattr(owner, '_postflight_checklists', None)
    if state is None or state.history is not owner.hud_history:
        state = PostflightChecklists(owner.hud_history)
        owner._postflight_checklists = state
    return state


def parse_postflight(phrase):
    for mission in ('', *MISSIONS):
        target = (mission.lower()+' ' if mission else '')+'postflight'
        if phrase in ('run '+target, 'report '+target, 'report '+target+' checklist'):
            return 'postflight-report', (mission, '')
        if phrase == 'reset '+target+' checklist':
            return 'postflight-reset', (mission, '')
        items = COMMON_ITEMS + tuple(item for group in MISSION_ITEMS.values() for item in group)
        for item in items:
            for verb in ('confirm', 'unconfirm'):
                if phrase == f'{verb} {target} {item}':
                    return 'postflight-'+verb, (mission, item)
    return None


def review(owner, mission, now):
    store = owner.manual_awareness
    warnings = store.warnings(now)
    missing = [label for key, label in LABELS.items() if key not in store.fresh(now)]
    lines = [checklists_for(owner).summary(mission)]
    if warnings:
        lines.append('Active warnings remain: '+store.message(warnings[0],now))
        if len(warnings)>1:
            lines.append('Also check '+', '.join(LABELS[w[1]] for w in warnings[1:])+'.')
    if missing:
        lines.append('Unknown or expired — '+', '.join(missing)+'.')
    lines.append('Confirm new readings after servicing. Run a fresh preflight before departure.')
    return ' '.join(lines)


def command_response(owner, command, now, default_mission=''):
    action, (mission, item) = command
    mission = selected_mission(owner.manual_awareness, mission or default_mission)
    state = checklists_for(owner)
    if action == 'postflight-reset':
        state.reset(mission)
        prefix = mission+' postflight checklist reset. '
    elif action in ('postflight-confirm', 'postflight-unconfirm'):
        checked = action == 'postflight-confirm'
        if not state.change(mission,item,checked):
            return f'{item.capitalize()} is not part of the {mission} postflight checklist. Nothing changed.'
        prefix = f'{item.capitalize()} '+('reviewed by player. ' if checked else 'marked pending. ')
    else:
        prefix = ''
    return prefix+review(owner,mission,now)
