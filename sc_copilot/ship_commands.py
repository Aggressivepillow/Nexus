"""Countermeasures, scan mode, power and flight ready by the player's words (owner reports 2026-12-23).

The game lists a separate launch action for flares (decoys) and chaff (noise), so naming one launches that one with
nothing to switch first. The telemetry does not say which is selected, so a bare "deploy countermeasure" uses the game's
own "launch countermeasure" action when it lists one, and otherwise asks which. Only picks from the game's own action
list; action_intent.match returns the pick to the ordinary proposal path and its limits. On and off use the game's "set" actions,
never a toggle, so saying one twice does no harm. Coolers, life support, radar and gravity have no such action. Pure.
"""
import re
from .game_actions import normalized

LEAD=re.compile(r'^(?:(?:hey |ok |okay )?nexus[, ]+)?(?:(?:please|can you|could you|would you|go ahead and|alright|all right|okay|let\'?s)[, ]+)*')
VERB=r'(?:deploy|launch|fire|drop|pop|release|use|shoot)'
ONE=r'(?: (?:a|an|the|my|some|more|another))?(?: (?:a|some))?'
# "shaft" is what speech recognition made of "chaff" on the owner's PC.
NAMES={'decoy':r'(?:flares?|decoys?)(?: countermeasures?)?','noise':r'(?:chaff?s?|chafe|shaff?|shaft|noises?)(?: countermeasures?)?',
       'either':r'counter ?(?:measures?|measutre)'}
LAUNCH=tuple((kind,re.compile(r'(?:'+VERB+ONE+' '+words+r'(?: (?:now|please))*[,.]? ?)+')) for kind,words in NAMES.items())
# A request for a specific count must never fall through to a guessed launch or weapon trigger.
COUNTED=re.compile(VERB+r' (?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|a burst of(?: \d{1,3})?) '
                   r'(?:decoys?|flares?|chaff|noises?|counter ?measures?)(?: now| please)?')
SCAN=re.compile(r'(?:(?:switch|change|go|swap|set|put (?:me|us|the ship))(?: back)?(?: (?:to|into|in))? (?:the )?(?:radar(?: scan(?:ning)?)?(?: mode)?|scan(?:ning)?(?: mode)?)'
                r'|(?:(?:enter|enable|activate|turn on) )?(?:the )?(?:radar )?(?:scan|scanning) mode)(?: (?:now|please))*')
# Whole sentences only. Systems the player can name, by the word used in the game's action ids where there is one.
THE=r'(?:(?:the|my|our|all(?: the)?) )?(?:ship\'?s? )?'
SYSTEMS={'shields':r'shields?(?: generators?| power)?','weapons':r'weapons?(?: power)?','thrusters':r'(?:engines?|thrusters?)(?: power)?',
         'coolers':r'(?:coolers?|cooling)','life support':r'life support','radar':r'(?:radar|sensors?)','gravity':r'(?:artificial )?gravity(?: generators?)?',
         'all':r'(?:(?:all )?power|everything|(?:all )?(?:the )?systems|power ?plants?|ship)'}
ON_VERB=r'(?:turn on|switch on|power (?:on|up)|activate|enable|bring up|bring online|raise|start(?: up)?)'
OFF_VERB=r'(?:turn off|switch off|power (?:off|down)|shut (?:off|down)|deactivate|disable|kill|cut|drop|lower)'
def _power(words,state):
    verb,after=(ON_VERB,r'(?:on|online|up)') if state=='on' else (OFF_VERB,r'(?:off|offline|down)')
    return re.compile(r'(?:'+verb+' '+THE+words+'|(?:(?:turn|switch|power|shut|bring) )?'+THE+words+' (?:back )?'+after+'|(?:turn|switch|power|shut|bring) '+after+' '+THE+words+r')(?: back(?: on| up)?)?(?: (?:now|please))*')
POWER_RULES=tuple((name+' '+state,_power(words,state)) for name,words in SYSTEMS.items() for state in ('on','off'))
FLIGHT=re.compile(r'(?:(?:get |make )?(?:(?:me|us|her|the ship) )?(?:flight(?:, |[- ]?)ready(?: mode)?|(?:flight|flt\.?) systems?,? ready|ready (?:to|for) (?:fly|flight))|(?:fire|start|boot|wake|spin|power) (?:it|her|this thing|the ship|the bird) up'
                  r'|(?:fire|start|boot|wake|spin) up (?:the )?(?:ship|bird)|wake (?:her|the ship) up|start (?:the )?ship|all systems (?:on|online|go)|(?:bring )?(?:everything|all systems) online)(?: (?:now|please|captain))*')
# These ships expose one close-all action. Never use the toggle or a lock as a substitute.
CLOSE=re.compile(r'(?:close|shut) (?:all )?(?:(?:the|my|our) )?(?:exterior|external|outside|terior) doors(?: (?:now|please))*')
RAMP=re.compile(r'(?:close|shut) (?:(?:the|my|our) )?(?:(?:cargo|rear|back) )?ramp(?: (?:now|please))*')
# Exterior lights and cockpit light amplification (LAMP) are different controls.
LIGHTING=tuple((name+' '+state,re.compile(
    r'(?:(?:turn|switch) '+state+' '+THE+words+'|'+verb+' '+THE+words+
    r'|(?:(?:turn|switch) )?'+THE+words+' '+state+r')(?: (?:now|please))*'))
    for name,words in (('lights',r'(?:(?:ship|exterior|external|outside) )?(?:lights|headlights)'),
                       ('lamp',r'(?:lamp|l\.? ?a\.? ?m\.? ?p\.?|night[- ]?vision|light amplification)(?: mode)?'))
    for state,verb in (('on',r'(?:enable|activate)'),('off',r'(?:disable|deactivate)')))
STEP=r'(?:(?:put|send|divert|route|give|move|add) )?'
PIP=r'(?:pips?|blocks?|ticks?|bars?)'          # the owner's words for the power management blocks
# "max shields": one step of that system held, never repeated presses (owner decision 2026-12-27).
MAXED=r'max(?:imum|imi[sz]e)? (?:(?:power )?(?:to )?)?(?:the )?(?P<c>shields|weapons|engines|thrusters)(?: power)?'
HOLD_MS=2000
MORE=re.compile(STEP+r'(?:(?:more|extra|all(?: the)?|a|one(?: more)?|another) )?(?:the )?(?:power(?: '+PIP+')?|energy|'+PIP+r') (?:in)?to (?:the )?(?P<a>shields|weapons|engines|thrusters)'
                r'|(?:(?:more|extra) (?:power|'+PIP+r') (?:in|for|on) |(?:increase|boost) (?:the )?(?:power (?:to|for) )?)(?P<b>shields|weapons|engines|thrusters)(?: power| '+PIP+r')?'
                r'|'+MAXED)
LESS=re.compile(r'(?:(?:less|reduce|decrease|lower) (?:the )?(?:(?:power|'+PIP+r') (?:to|in|for) )(?:the )?(?P<a>shields|weapons|engines|thrusters)|less (?P<b>shield|weapon|engine|thruster) (?:power|'+PIP+r')'
                r'|(?:take|remove) (?:power|(?:a|one) '+PIP+r') (?:from|off|out of) (?:the )?(?P<c>shields|weapons|engines|thrusters))')
RESET=re.compile(r'(?:reset|balance|even out) (?:the |my )?(?:power(?: '+PIP+r')?|'+PIP+r'|capacitors?)(?: (?:distribution|assignment))?')
ACTIONS={'decoy':('v_weapon_countermeasure_decoy_launch','v_countermeasure_decoy_launch'),
         'noise':('v_weapon_countermeasure_noise_launch','v_countermeasure_noise_launch'),
         'either':('v_weapon_countermeasure_launch','v_weapon_launch_countermeasure'),
         'lights on':('v_lights_on',),'lights off':('v_lights_off',),
         'lamp on':('v_light_amplification_on',),'lamp off':('v_light_amplification_off',),
         'scan':('v_set_scan_mode',),   # "set", never "toggle": asking twice must not leave scan mode
         'flight ready':('v_flightready',),'close exterior':('v_close_all_doors',),'reset pips':('v_engineering_assignment_reset',),
         'all on':('v_power_set_on',),'all off':('v_power_set_off',),
         **{f'{name} {state}':(f'v_power_set_{name}_{state}',) for name in ('shields','weapons','thrusters') for state in ('on','off')},
         **{f'{name} {way}':(f'v_engineering_assignment_{"engine" if name=="thrusters" else name}_{way}',) for name in ('shields','weapons','thrusters') for way in ('increase','decrease')}}
CALLED={'decoy':'launching flares','noise':'launching chaff','scan':'scan mode','flight ready':'flight ready','reset pips':'resetting your power'}
NO_SWITCH={'coolers':'the coolers','life support':'life support','radar':'the radar','gravity':'gravity'}


def parse(text):
    """What the whole sentence asks for (a key of ACTIONS, or a system with no switch), else None."""
    phrase=LEAD.sub('',normalized(text),count=1)
    if not phrase or len(phrase)>120:return None
    if re.fullmatch(r'counter ?measures? fire(?: (?:now|please))*',phrase):return 'either'
    if COUNTED.fullmatch(re.sub(r'(?<=\d)(?=[a-z])',' ',phrase)):return 'burst'
    if re.fullmatch(r'(?:switch to|select) (?:decoys?|flares?|chaff|noise|counter ?measures?)',phrase):return 'select defense'
    for kind,pattern in LAUNCH:
        if pattern.fullmatch(phrase):return kind
    if SCAN.fullmatch(phrase):return 'scan'
    if FLIGHT.fullmatch(phrase):return 'flight ready'
    if CLOSE.fullmatch(phrase) or RAMP.fullmatch(phrase):return 'close exterior'
    for kind,pattern in LIGHTING:
        if pattern.fullmatch(phrase):return kind
    if RESET.fullmatch(phrase):return 'reset pips'
    for way,pattern in (('increase',MORE),('decrease',LESS)):
        if found:=pattern.fullmatch(phrase):
            name=next(v for v in found.groups() if v).rstrip('s')
            return {'shield':'shields','weapon':'weapons'}.get(name,'thrusters')+' '+way
    for kind,pattern in POWER_RULES:
        if pattern.fullmatch(phrase):return kind
    return None


def unconfirmed(action,values):
    """A delayed observation only. The door field covers the ship as a whole, never one ramp."""
    if action.startswith(('v_lights_','v_light_amplification_')):
        from .ship_state import full
        key,label=('night_vision','Night vision') if 'amplification' in action else ('vehicle_lights_enabled','Exterior lights')
        value=full(values).get(key)
        if type(value) is bool and value!=action.endswith('_on'):
            return f"{label} still {'on' if value else 'off'} after the request."
    if action in ('v_lock_all_doors','v_unlock_all_doors'):
        lock=values.get('door_lock_state')
        if action=='v_lock_all_doors' and lock=='DOOR_LOCK_STATE_UNLOCKED':return 'The ship still reports unlocked doors.'
        if action=='v_unlock_all_doors' and lock=='DOOR_LOCK_STATE_LOCKED':return 'The ship still reports locked doors.'
    if action=='v_flightready':
        if values.get('power_powerplants') is False:return 'Flight ready was sent, but the power plant still reads off.'
        if values.get('power_engines') is False:return 'Flight ready was sent, but the engines still read off.'
    if action=='v_close_all_doors' and values.get('door_open_state')=='DOOR_OPEN_STATE_OPENED':
        return 'Close all doors was sent, but the ship still reports open doors.'
    return ''


def maxed(text):
    """The system a "max ..." sentence names, else None."""
    found=re.fullmatch(MAXED,LEAD.sub('',normalized(text),count=1))
    return found['c'] if found else None


def pick(kind,allowed):
    """('propose', Action), ('say', why nothing was sent), or None to leave an on/off request to the ordinary word matching."""
    by_name={a.name:a for a in allowed}
    for name in ACTIONS.get(kind,()):
        if name in by_name:return 'propose',by_name[name]
    if kind=='select defense':return 'say','The game offers no selector here. Optional countermeasure keys have their own selection in Operations.'
    if kind=='burst':return 'say',"I can't set a launch count. Use the game's decoy burst controls for flares. Nothing sent."
    if kind in ('lamp on','lamp off'):
        return 'say',"Night vision isn't available from this seat. Nothing sent."
    if kind=='close exterior':return 'say',"The game isn't offering close all doors right now. Nothing sent."
    if kind in ('decoy','noise','either'):
        available=[c for c in ('decoy','noise') if any(n in by_name for n in ACTIONS[c])]
        if kind!='either' or len(available)<2:
            label={'decoy':'flares','noise':'chaff','either':'countermeasures'}[kind]
            return 'say',f"The game does not expose a direct launch for {label}. Nothing sent."
    if kind=='either':
        return 'say',('Flare or chaff? The game doesn\'t tell me which one you have selected. Say "deploy flare" or "deploy chaff". Nothing sent.')
    system,_,way=kind.rpartition(' ')
    if system in NO_SWITCH:return 'say',f'The game has no on or off switch I can use for {NO_SWITCH[system]}, so nothing was sent.'
    if way in ('on','off','increase','decrease'):return None
    called=CALLED.get(kind) or system+' pips'
    return 'say',f'The game isn\'t offering me an action for {called} right now, so nothing was sent.'
