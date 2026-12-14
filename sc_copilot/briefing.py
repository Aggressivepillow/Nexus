"""Read-only, deterministic goal-sensitive planning; no inferred ship state."""
from .intelligence import preferences
from .awareness import snapshot_match

CHECKLISTS = {
    'mining': 'Confirm mining head, refinery or sale destination, cargo capacity and extraction conditions in game.',
    'salvage': 'Confirm salvage equipment, contract eligibility, storage capacity and sale destination.',
    'trade': 'Verify stock, demand, prices, cargo capacity and route in the live game before committing funds.',
    'hauling': 'Verify pickup and delivery locations, cargo dimensions, contract deadline and available capacity.',
    'combat': 'Check mission objectives, actual ship systems, ammunition and retreat options in game.',
    'medical': 'Confirm medical equipment, rescue location and safe evacuation arrangements.',
    'exploration': 'Confirm navigation, fuel, destination access and return plan using in-game instruments.',
}


def goal_guidance(goal):
    import re
    words=set(re.findall(r'[a-z]+',str(goal).lower()))
    return [text for name,text in CHECKLISTS.items() if name in words]


def briefing(kb, context):
    profile=preferences(kb)
    lines=['Player briefing (declared preferences, recognized markers and experimental observations when available; verify in game).']
    for key in ('ship','location','goal'):
        lines.append(f'{key.title()} (player-declared): {profile.get(key) or "unknown"}')
    lines.append(str(context)[:1600] or 'No monitoring context.')
    lines.append(snapshot_match(kb,context))
    if profile.get('location'):
        from .fleet_tools import command
        try:lines.append(command(kb,'/threats',[profile['location']]))
        except ValueError:lines.append('Location threat unknown: declared location not uniquely identified in snapshot.')
    if profile.get('ship'):
        from .fleet_tools import command
        try:lines.append(command(kb,'/maintenance',[profile['ship']]))
        except ValueError:lines.append('Condition unknown: declared ship not uniquely identified in snapshot.')
    from .completion import recommend
    lines.append(recommend(kb, include_registers=False))
    lines.extend(goal_guidance(profile.get('goal','')) or ['Set a goal using /profile-set goal | mining (or another activity). Verify current state in game.'])
    from .exploration import next_steps
    lines.append(next_steps(kb))
    return '\n'.join(lines)
