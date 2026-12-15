"""Vehicle access indicators, not proof of physical security or occupancy."""
from .engineering_observations import observed

def report(state):
    opened=observed(state,'door_open_state')
    locked=observed(state,'door_lock_state')
    lights=observed(state,'vehicle_lights_enabled')
    lines=['Experimental vehicle access observations; verify in game.',
           'Door indicator: '+({'DOOR_OPEN_STATE_OPENED':'reported open','DOOR_OPEN_STATE_CLOSED':'reported closed'}.get(opened,'unknown'))+'.',
           'Lock indicator: '+({'DOOR_LOCK_STATE_UNLOCKED':'reported unlocked','DOOR_LOCK_STATE_LOCKED':'reported locked'}.get(locked,'unknown'))+'.',
           'Vehicle lights: '+('reported enabled' if lights is True else 'reported disabled' if lights is False else 'unknown')+'.']
    if opened=='DOOR_OPEN_STATE_OPENED' or locked=='DOOR_LOCK_STATE_UNLOCKED':
        lines.append('If securing the vehicle is your intention, verify door and lock indicators in game.')
    lines.append('These indicators do not establish individual hatch states, occupancy, ownership or whether the vehicle is secure. No controls are sent.')
    return '\n'.join(lines)
