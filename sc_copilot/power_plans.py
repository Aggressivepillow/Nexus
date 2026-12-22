"""Power plans: named ship setups (travel, combat, stealth, mining) turned into the few game actions that get there.

Owner request 2026-12-21: suggest power changes from the ship's state (weapons off while travelling, combat power when
under fire) and let the player apply a plan in one go. Rules (CLAUDE.md, CIG acceptable use):
- Nothing here sends anything. resolve() only works out which listed actions a plan needs right now; desktop.py puts
  them through Window.send_chain (game_actions.Gate rate limits, at most 3, all or nothing).
- A plan runs only from the player's own words: "combat power", "travel power", or "yes" to a power tip that
  anticipation.py just gave (a 30 s session_memory question). Never from telemetry or a timer.
- Actions come from the game's own list. Set-on/off ids are preferred; a toggle id is used only when telemetry says
  the current state, so a toggle can never flip a system the wrong way. Steps already in place are skipped.
Telemetry power states come from VehiclePowerState (SDK 5.0.4), read as power_<system> by flight_fields.
The owner's 0.9.14 self-test (2026-12-22, Apollo Medivac) lists v_power_set_<weapons|shields|thrusters>_on/off and
v_master_mode_set_scm/_nav/_cycle, but no v_master_mode_set_stealth although the SDK names it. The id is still used if a
ship lists it; cycle is not, because where it lands is unknown. Missing steps are named in the reply instead of guessed.
"""
import re
from .game_actions import allowed_actions,normalized

MODES={'nav':'VEHICLE_MASTER_MODE_NAVIGATION','scm':'VEHICLE_MASTER_MODE_SCM','stealth':'VEHICLE_MASTER_MODE_STEALTH'}
# system -> telemetry key, set ids (on, off), toggle ids
SYSTEMS={
    'weapons':('power_weapons',('v_power_set_weapons_on','v_power_set_weapons_off'),('v_power_toggle_weapons',)),
    'shields':('power_shield_generators',('v_power_set_shields_on','v_power_set_shields_off'),('v_power_toggle_shields',)),
    'engines':('power_engines',('v_power_set_thrusters_on','v_power_set_thrusters_off'),('v_power_toggle_thrusters',)),
}
# Each plan is at most 3 steps (Window.send_chain limit). ('mode', name) or (system, wanted on/off).
PLANS={
    'travel':(('weapons',False),),
    'combat':(('mode','scm'),('weapons',True),('shields',True)),
    'stealth':(('mode','stealth'),('weapons',False)),
    'mining':(('weapons',False),),
}
LABELS={'travel':'travel','combat':'combat','stealth':'stealth','mining':'mining and salvage'}
WORDS={'travel':'travel','travelling':'travel','traveling':'travel','cruise':'travel','cruising':'travel','quantum':'travel',
       'combat':'combat','fight':'combat','fighting':'combat','battle':'combat','weapons':'combat',
       'stealth':'stealth','stealthy':'stealth','quiet':'stealth','sneaky':'stealth',
       'mining':'mining','salvage':'mining','salvaging':'mining','work':'mining'}
_W='|'.join(sorted(WORDS,key=len,reverse=True))
REQUEST=re.compile(r'^(?:(?:set|switch|go|change|put)(?: (?:me|us|the ship|power))?(?: (?:to|into|in|for))? )?(?:the )?'
                   r'(?:(?P<a>'+_W+r') (?:power|power plan|power profile|power setup|power mode|setup|loadout plan)'
                   r'|(?:power plan|power profile|power setup) (?:for )?(?P<b>'+_W+r'))$')
LIST=re.compile(r'^(?:what|which|list)(?: are)?(?: the| my)? power (?:plans|profiles|setups)(?: are there| do you have| can you do)?$')


def request(text):
    """The plan named by the player's words ("combat power", "power plan travel"), 'list', or None."""
    from .action_intent import POLITE
    phrase=POLITE.sub('',normalized(text).rstrip('?'),count=1)
    if not phrase:return None
    if LIST.match(phrase):return 'list'
    match=REQUEST.match(phrase)
    return WORDS[match['a'] or match['b']] if match else None


def describe_plans():
    return ('Power plans: travel (weapons off), combat (SCM, weapons and shields on), stealth (weapons off; you switch stealth mode by hand if I have no command for it) '
            'and mining (weapons off so the tool gets the power). Say "combat power", for example.')


def resolve(plan,values,catalog):
    """(actions, done, missing) for a plan now: listed Actions to send in order, steps already in place, and steps the
    game offers no usable id for (or the state is unknown and only a toggle exists)."""
    if plan not in PLANS:raise ValueError('Unknown power plan.')
    values=values if isinstance(values,dict) else {}
    by_name={a.name:a for a in allowed_actions(catalog)}
    actions=[];done=[];missing=[]
    for system,wanted in PLANS[plan]:
        if system=='mode':
            label=wanted.upper()+' mode'
            if values.get('master_mode')==MODES[wanted]:done.append(label);continue
            action=by_name.get('v_master_mode_set_'+wanted)
            (actions.append(action) if action else missing.append(label));continue
        key,sets,toggles=SYSTEMS[system]
        state=values.get(key);label=f'{system} {"on" if wanted else "off"}'
        if state is wanted:done.append(label);continue
        action=by_name.get(sets[0 if wanted else 1])
        if action is None and type(state) is bool:action=next((by_name[t] for t in toggles if t in by_name),None)
        (actions.append(action) if action else missing.append(label))
    return actions,done,missing


def summary(plan,actions,done,missing):
    """Reply when nothing is sent (all in place or nothing usable)."""
    label=LABELS[plan]
    if not actions and not missing:return f'Already set for {label}: '+', '.join(done)+'.'
    # A master mode is missing only when the game lists no id for it, so say that plainly (stealth has none, see above).
    modes=[m for m in missing if m.endswith(' mode')];rest=[m for m in missing if m not in modes]
    gap=''.join(f' I have no command for {"stealth mode" if m=="STEALTH mode" else m}, so switch to it by hand if your ship has it.' for m in modes)
    if rest:gap+=f' The game isn\'t offering an action for {", ".join(rest)} (or I can\'t tell its current state), so do that one by hand.'
    return (f'Nothing sent for {label}.' if not actions else '')+gap
