"""Countermeasures and scan mode by the player's words (owner report 2026-12-23: "deploy flare" did nothing).

The game lists a separate launch action for flares (decoys) and chaff (noise), so naming one launches that one with
nothing to switch first. The telemetry does not say which is selected, so a bare "deploy countermeasure" uses the game's
own "launch countermeasure" action when it lists one, and otherwise asks which. Only picks from the game's own action
list; action_intent.match returns the pick to the ordinary proposal path and its limits. Pure.
"""
import re
from .game_actions import normalized

LEAD=re.compile(r'^(?:(?:hey |ok |okay )?nexus[, ]+)?(?:(?:please|can you|could you|would you|go ahead and) )*')
VERB=r'(?:deploy|launch|fire|drop|pop|release|use|shoot)'
ONE=r'(?: (?:a|an|the|my|some|more|another))?(?: (?:a|some))?'
# "shaft" is what speech recognition made of "chaff" on the owner's PC.
NAMES={'decoy':r'(?:flares?|decoys?)(?: countermeasures?)?','noise':r'(?:chaff?s?|chafe|shaff?|shaft|noise)(?: countermeasures?)?',
       'either':r'counter ?measures?'}
LAUNCH=tuple((kind,re.compile(r'(?:'+VERB+ONE+' '+words+r'(?: (?:now|please))*[,.]? ?)+')) for kind,words in NAMES.items())
SCAN=re.compile(r'(?:(?:switch|change|go|swap|set|put (?:me|us|the ship))(?: back)?(?: (?:to|into|in))? (?:the )?(?:radar(?: scan(?:ning)?)?(?: mode)?|scan(?:ning)?(?: mode)?)'
                r'|(?:(?:enter|enable|activate|turn on) )?(?:the )?(?:radar )?(?:scan|scanning) mode)(?: (?:now|please))*')
ACTIONS={'decoy':('v_weapon_countermeasure_decoy_launch','v_countermeasure_decoy_launch'),
         'noise':('v_weapon_countermeasure_noise_launch','v_countermeasure_noise_launch'),
         'either':('v_weapon_countermeasure_launch','v_weapon_launch_countermeasure'),
         'scan':('v_set_scan_mode',)}   # "set", never "toggle": asking twice must not leave scan mode
CALLED={'decoy':'launching flares','noise':'launching chaff','scan':'scan mode'}


def parse(text):
    """'decoy', 'noise', 'either' or 'scan' when the whole sentence asks for one of these, else None."""
    phrase=LEAD.sub('',normalized(text),count=1)
    if not phrase or len(phrase)>120:return None
    for kind,pattern in LAUNCH:
        if pattern.fullmatch(phrase):return kind
    return 'scan' if SCAN.fullmatch(phrase) else None


def pick(kind,allowed):
    """('propose', Action) or ('say', why nothing was sent)."""
    by_name={a.name:a for a in allowed}
    for name in ACTIONS[kind]:
        if name in by_name:return 'propose',by_name[name]
    if kind=='either':
        return 'say',('Flare or chaff? The game doesn\'t tell me which one you have selected. Say "deploy flare" or "deploy chaff". Nothing sent.')
    return 'say',f'The game isn\'t offering me an action for {CALLED[kind]} right now, so nothing was sent.'
