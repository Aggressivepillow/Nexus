"""Co-pilot mode: short spoken answers about the ship from live telemetry, plus voice shortcuts to existing advisors.

Read-only. status_answer() answers from the latest fresh telemetry frame without the model, so it is quick and
can't make numbers up. route() turns a few everyday phrases into the existing slash commands (briefing, rumor,
explore mode, session recap). Nothing here sends game input.
"""
import re
from .game_actions import normalized
from .ship_state import POWER

TOPICS=(
    ('fuel',re.compile(r'\b(?:fuel|hydrogen|h2|gas)\b')),
    ('quantum_fuel',re.compile(r'\bquantum fuel\b|\bqt fuel\b')),
    ('shields',re.compile(r'\bshields?\b')),
    ('hull',re.compile(r'\bhull\b|\bdamage\b(?!.*\b(?:to|on|for|in) (?:(?:my|our|the) )?(?:wallet|balance|bank|account|credits|auec|money|savings)\b)')),   # not a sore wallet
    ('law',re.compile(r'\b(?:crime ?stat|wanted|armistice|jurisdiction|bounty on me)\b')),
    ('quantum',re.compile(r'\b(?:eta|arrive|arrival|how long until|quantum travel)\b')),
    ('contract',re.compile(r'\b(?:contract|objective|mission)\b')),
    ('money',re.compile(r'\b(?:balance|how much money|auec|credits|wallet|bank account)\b')),
    ('location',re.compile(r'\bwhere am i\b|\bwhere are we\b|\bcurrent location\b|\bmy location\b')),
    ('status',re.compile(r'\b(?:status report|ship status|sitrep|how(?:\'s| is) (?:the|my) ship|systems check)\b|\b(?:current|my) status(?: report)?(?: please)?$')),
)
HAPPENED=re.compile(r'\bwhat(?: just)? happened to (?:my|the|our) ship\b|\bwhat(?:\'s| is) (?:wrong|damaged) (?:with|on) (?:my|the|our) ship\b')
# Only short questions about the player's own ship or situation; not "what fuel does a Cutlass use".
OWN=re.compile(r'\b(?:my|our|we|i|me|the ship|status|sitrep|eta|where am i|where are we)\b')
GENERAL=re.compile(r'^(?:how (?:do|can|should|would) (?:i|we|you) (?!do(?:ing)?\b|look\b|stand\b)|how to |why |what happens )|\b(?:best|which|what ships?|afford with|compare|buy|recommend|price|cost|does a|do the|of a|for a)\b|(?<!my )(?<!our )\b(?:strongest|toughest|fastest) (?:size \w+ )?(?:shields?|hull|quantum|ship)\b')

# "I'm almost out of gas, anywhere to top up?" asks for a place or for help, not for the gauge (understand.py works it out).
SEEKS=re.compile(r"\b(?:anywhere|somewhere|any place|nearest|closest|who(?:'s| is| has| can| could| will| would| fixes| sells| does)(?: got)?|anything (?:close|near)|(?:what|which) [\w'-]+(?: [\w'-]+)? should (?:i|we)|where (?:can|could|do|should|would|might) (?:i|we)|how did my)\b")


def topic(text):
    from .ship_state import asks
    from .body_ask import parse as about_body
    return known_topic(text) or ('ship_state' if asks(text) else 'body' if about_body(text) else None)


def known_topic(text):
    from .telemetry_preflight import kind
    checked=kind(text)   # pre-flight check and door/gear/lights questions (telemetry_preflight)
    if checked is not None:return checked
    phrase=re.sub(r'\bhull [b-e]\b|\b(?:the|a) hull a\b','',normalized(text))   # the Hull ships are not the player's own hull
    if not phrase or len(phrase)>120 or phrase.startswith('/') or GENERAL.search(phrase) or SEEKS.search(phrase) or not OWN.search(phrase):return None
    if HAPPENED.search(phrase):return 'damage'
    for name,pattern in TOPICS:
        if name=='fuel' and TOPICS[1][1].search(phrase):return 'quantum_fuel'
        if pattern.search(phrase):return name
    return None


def pct(values,key):
    value=values.get(key)
    return f'{value:.0f} percent' if type(value) in (int,float) and 0<=value<=100 else None


def status_answer(text,values,fresh,status='disconnected'):
    """Short spoken answer, or None when text isn't a question about the player's own live state."""
    from .ship_state import answer as state_answer
    direct=state_answer(text,values,fresh,status)   # "is my landing gear up?": yes or no first
    if direct is not None:return direct
    name=topic(text)
    if name is None:return None
    if name in ('preflight','doors','gear','lights'):
        from .telemetry_preflight import answer
        from .ship_preflight import parse_preflight
        # No live frame: "run preflight" still gets the player-reported review (ship_voice via Window.hud_command).
        if name=='preflight' and (not fresh or not values) and parse_preflight(normalized(text)):return None
        return answer(text,values,fresh,status)
    if not fresh or not values:
        return f'I have no live telemetry right now ({status}). Connect official game telemetry in Operations, then ask again.'
    from .actor_situation import where,describe
    def say(*parts):
        parts=[p for p in parts if p]
        return '. '.join(parts)+'.' if parts else 'The game is not reporting that right now.'
    if name=='fuel':
        return say(pct(values,'hydrogen_fuel_pct') and 'Hydrogen '+pct(values,'hydrogen_fuel_pct'),
                   pct(values,'quantum_fuel_pct') and 'Quantum '+pct(values,'quantum_fuel_pct'))
    if name=='quantum_fuel':return say(pct(values,'quantum_fuel_pct') and 'Quantum fuel '+pct(values,'quantum_fuel_pct'))
    if name=='shields':return say(pct(values,'shield_pct') and 'Shields at '+pct(values,'shield_pct'))
    if name=='hull':return say(pct(values,'hull_pct') and 'Hull at '+pct(values,'hull_pct'))
    if name=='location':return say(where(values) and 'You are at '+where(values))
    if name=='money':
        balance=values.get('actor_uec_balance')
        return say(f'Balance {balance:,} aUEC' if type(balance) is int and balance>=0 else None)
    if name=='law':
        crime=values.get('crime_stat')
        parts=[f'CrimeStat {crime}. Avoid checkpoints and armistice landing zones' if type(crime) is int and crime>0 else
               ('No CrimeStat' if type(crime) is int else None)]
        if values.get('armistice_zone') is True:parts.append('You are in an armistice zone')
        if values.get('jurisdiction'):parts.append('Jurisdiction '+str(values['jurisdiction']))
        return say(*parts)
    lines=describe(values)
    if name=='quantum':
        line=next((l for l in lines if l.startswith('Quantum ')),None)
        return say(line or 'Not in quantum travel')
    if name=='contract':
        return say(*[l for l in lines if l.startswith(('Contract:','Next objective:'))] or ['No tracked contract'])
    lights=[k[8:].replace('_',' ') for k,v in values.items() if k.startswith('warning_') and isinstance(v,str) and ('_MAJOR_' in v or '_MINOR_' in v)]
    if name=='damage':   # the game reports no cause, only how things stand now
        off=[label for key,label in POWER.items() if values.get(key) is False and key!='power_gravity_generators']
        now=say(pct(values,'hull_pct') and 'hull '+pct(values,'hull_pct'),pct(values,'shield_pct') and 'shields '+pct(values,'shield_pct'),
                off and 'Switched off: '+', '.join(off),('Warnings: '+', '.join(lights)) if lights else 'No warning lights')
        return "The game doesn't tell me what caused it. Right now: "+now
    if values.get('actor_locomotion')=='ACTOR_LOCOMOTION_STATE_ON_FOOT':   # no ship to report: the player instead
        from .body_ask import readings
        return say(*[l for l in ('On foot',where(values) and 'at '+where(values),readings(values).rstrip('.')) if l])
    # status: the at-a-glance numbers, spoken.
    return say(values.get('ship_class') if isinstance(values.get('ship_class'),str) else None,
               pct(values,'shield_pct') and 'shields '+pct(values,'shield_pct'),pct(values,'hull_pct') and 'hull '+pct(values,'hull_pct'),
               pct(values,'hydrogen_fuel_pct') and 'hydrogen '+pct(values,'hydrogen_fuel_pct'),
               pct(values,'quantum_fuel_pct') and 'quantum '+pct(values,'quantum_fuel_pct'),
               ('Warnings: '+', '.join(lights[:4])) if lights else 'No warning lights')


RUMOR=re.compile(r'^(?:(?:tell me|give me|got|any|share)\s+)?(?:a\s+|any\s+)?rumou?rs?(?:\s+(?:about|for|on|at|near)\s+(?P<place>[a-z0-9][a-z0-9 \'\-]{1,60}))?$')
EXPLORE=re.compile(r'^(?:turn\s+)?(?:rumou?r|explore)\s+mode\s+(?P<mode>on|off)$|^(?:turn|switch)\s+(?P<mode2>on|off)\s+(?:rumou?r|explore)\s+mode$')
BRIEFING=re.compile(r'^(?:what should (?:i|we) do(?: next| now)?|what(?:\'s| is) next|give me a briefing|briefing|daily briefing)$')
RECAP=re.compile(r'^(?:session (?:recap|debrief|summary)|debrief(?: me)?|recap|how did (?:i|we) do|what did (?:i|we) earn(?: today| this session)?)$')

# Questions about tonight across sessions (session_log.answer): ('night', kind).
TONIGHT=r"(?: so far)?(?: tonight| today| this evening)?(?: so far)?"
NIGHT=(('night',re.compile(r"^(?:(?:give me |read me )?(?:the |a |my )?(?:nightly|night'?s|tonight'?s|evening) (?:summary|recap|report|debrief)"
                            r"|how(?:'s| is| has| did) (?:my |the )?(?:night|evening|tonight) (?:going|been|gone|go)|how am i doing tonight)$")),
       ('earned',re.compile(r"^(?:how much (?:money |auec |uec )?(?:have i|did i|i've|have we|did we) (?:made|make|earned|earn)"
                            r"|what(?:'s| is| are) my (?:earnings|takings|profit)|what (?:have i|did i) (?:made|make)(?! of))"+TONIGHT+"$")),
       ('played',re.compile(r"^how long (?:have i|have we|did i|i've) (?:been )?(?:play(?:ing|ed)|on|flying|online)(?: for)?"+TONIGHT+"$")),
       ('contracts',re.compile(r"^(?:how many|what|which) (?:contracts|missions|jobs) (?:have i|did i|i've|have we) (?:finished|completed|done|turned in|finish|complete)"+TONIGHT+"$")))


def night_kind(text):
    phrase=re.sub(r'^(?:(?:hey |ok |okay )?nexus[, ]+)?','',normalized(text).replace('’',"'"),count=1)
    for kind,pattern in NIGHT:
        if pattern.match(phrase):return kind
    return None


def route(text,values=None):
    """('ask', slash command) | ('reply', text) | ('recap', None) | ('night', kind) | ('trade', trade_ask.parse result) | ('crime', None) | ('trade_more', trade_more.parse result) | ('refuel', refuel_ask.parse result) | ('work', work_ask.parse result) | ('service'|'claim'|'contracts'|'gun'|'signature'|'fight'|'sun'|'sighting', parse result of that *_ask module) | ('market'|'events'|'org'|'base', parse result of that module) | ('deal', player_market.parse result, which saves a record) | None. values: latest fresh telemetry, used for rumor location."""
    phrase=normalized(text)
    if not phrase or len(phrase)>120:return None
    from .crime_ask import parse as crime_phrase
    if crime_phrase(text):return 'crime',None   # "I would like to perform crime": illegal runs and contracts (crime_ask)
    from . import base_plan,event_calendar,org_play,player_market
    for name,module in (('market',player_market),('events',event_calendar),('org',org_play),('base',base_plan)):   # local calendar and the player's own records
        asked=module.parse(text)
        if asked is not None:return ('deal' if name=='market' and asked[0]=='deal' else name),asked
    from .trade_more import parse as more_trade_question
    more=more_trade_question(text)
    if more is not None:return 'trade_more',more   # sell splits, mixed loads, several stops, history, loading (trade_more)
    from .item_value import parse as value_question
    if value_question(text) is not None:return 'ask',text.strip()   # "can I sell this?", "what's it worth?": answered locally
    from .work_ask import parse as work_question
    work=work_question(text)
    if work is not None:return 'work',work   # "should I run missions or trade?": session log and saved prices (work_ask)
    from .trade_ask import parse as trade_question
    trade=trade_question(text)
    if trade is not None:return 'trade',trade   # "best run from here with 96 SCU": saved prices, answered locally (trade_ask)
    from .refuel_ask import parse as refuel_question
    refuel=refuel_question(text)
    if refuel is not None:return 'refuel',refuel   # "where can I refuel?": saved location records (refuel_ask)
    from . import service_ask,claim_ask,contract_ask,gun_ask,signature_ask
    for name,module in (('service',service_ask),('claim',claim_ask),('contracts',contract_ask),('gun',gun_ask),('signature',signature_ask)):   # saved Wiki records, read-only
        asked=module.parse(text)
        if asked is not None:return name,asked
    from .local_time import parse as sun_question
    sun=sun_question(text)
    if sun is not None:return ('sighting' if sun['what'].startswith('saw ') else 'sun'),sun   # "is it night at Lorville?"; a reported sunset is saved (local_time)
    from .fight_ask import parse as fight_question
    fight=fight_question(text)
    if fight is not None:return 'fight',fight   # "how do I fight a Gladius?": ship records; the reply is None when no ship is named (fight_ask)
    phrase=re.sub(r'^(?:(?:hey |ok |okay )?nexus[, ]+)?(?:please |can you |could you )*','',phrase,count=1)
    match=EXPLORE.match(phrase)
    if match:return 'ask','/explore-mode '+(match['mode'] or match['mode2'])
    match=RUMOR.match(phrase)
    if match:
        place=match['place']
        if not place and values:
            names=values.get('location_names')
            place=names[-1] if isinstance(names,tuple) and names and isinstance(names[-1],str) else None
        return ('ask','/rumor '+place.strip()) if place else ('reply','Name a place, for example: tell me a rumor about Aberdeen.')
    if BRIEFING.match(phrase):return 'ask','/briefing'
    if RECAP.match(phrase):return 'recap',None
    kind=night_kind(phrase)
    if kind:return 'night',kind
    return None


READ_ONLY=('status','shortcut','recall','recap','cargo','spelling','mfd_help','quiet')   # uncertain speech never reaches a game action or a note


def joke_asked(text):
    """"Tell me a joke", but not the bare word in somebody's talk."""
    from .banter import JOKE,phrase
    said=phrase(text);return len(said.split())>=3 and JOKE.fullmatch(said) is not None


def _blueprint(text):
    from .blueprints_owned import parse
    return parse(text)


def _haul(text):
    from .hauling import parse
    return parse(text)


def _sum(text):
    from .scan_ask import parse as scan
    from .split_ask import parse as split
    from .refinery_yields import parse as refinery
    from .rock_break import parse as rock
    return scan(text) is not None or split(text) is not None or refinery(text) is not None or rock(text) is not None


def wake_command(text,warnings=(),*,catalog=(),bindings=None,memory=None):
    """Kind of local co-pilot command the words after the wake phrase ask for, or None.

    The strict background-question filter (game_input_policy.background_allowed) drops phrases such as
    "tell me a rumor" or "landing gear down" because they are not questions. These are answered by
    deterministic local handlers instead, and a game action only ever becomes a proposal that the player
    confirms separately. Pure: nothing is proposed, sent or saved here. Uncertain recognition (warnings)
    is accepted only for read-only kinds; it can never confirm an action or change reminders.
    """
    if not isinstance(text,str) or not normalized(text) or len(text)>240:return None
    from .game_actions import parse as action_parse,CONFIRM_PHRASES,CANCEL_PHRASES
    from .action_intent import instruction
    from .ship_state import short_phrase
    from .timed_reminders import parse as reminder_parse
    from .mfd_layouts import kind as mfd_kind
    from .glance import view_request
    from .situations import mode_request
    phrase=normalized(text)
    from .stop_talking import asked as stop_asked
    if stop_asked(text):return 'quiet'   # before every other reading: "stop" is never a game action
    from .black_box import asked as about_damage
    if about_damage(text):return 'status'   # read only: what the black box recorded
    from .handy import parse as about_handy
    if (small:=about_handy(text)) is not None:return None if warnings and small[0] not in ('again','show','work') else 'handy'   # her own voice and the player's list
    from .music import parse as about_music
    if about_music(text) is not None:return None if warnings else 'music'   # Windows' own media controls, never the game
    from .desktop_apps import parse as about_apps
    if about_apps(text) is not None:return None if warnings else 'apps'   # opens something, so never uncertain speech
    from . import verse_tools,game_backup
    if (verse:=verse_tools.parse(text)) is not None:return None if warnings and verse in verse_tools.SAVES else 'verse'
    if game_backup.asked(text) is not None:return None if warnings else 'verse'   # copies files, so never uncertain speech
    from .web_ask import parse as web_search
    if web_search(text) is not None:return None if warnings else 'web'   # their words go online, so never uncertain speech
    from .long_memory import saves,kind as memory_kind
    if memory is not None and saves(text) and memory_kind(memory,text) is not None:kind='remember'   # first, so uncertain speech never changes the memory
    elif (money:=memory.money.hears(text) if memory is not None and memory.money is not None else None) is not None:kind='shortcut' if money=='ask' else 'money'   # likewise
    elif (haul:=_haul(text))=='clear':kind='remember'   # empties a saved list, so never uncertain speech
    elif haul is not None:kind='shortcut'
    elif (noted:=_blueprint(text)) is not None and noted[0] in ('add','drop'):kind='remember'   # changes a saved list, so never uncertain speech
    elif noted is not None or _sum(text):kind='shortcut'
    elif view_request(text) is not None or mode_request(text) is not None:kind='view'
    elif (mfd:=mfd_kind(text)) is not None:kind='mfd' if mfd in ('save','clear') else 'mfd_help'
    elif topic(text) is not None:kind='status'
    elif (routed:=route(text)) is not None:kind='deal' if routed[0] in ('deal','sighting') else 'shortcut'   # these are saved, so uncertain speech never adds one
    elif phrase in CONFIRM_PHRASES or phrase in CANCEL_PHRASES:kind='confirm'
    elif action_parse(text,catalog or (),bindings or {}) is not None:kind='action'
    elif short_phrase(text) is not None:kind='offer'   # "gear up": says the state and offers the change, so not for uncertain speech
    elif reminder_parse(text) is not None:kind='reminder'
    elif instruction(text) is not None:kind='instruction'
    else:
        # Conversation layer: replies to Nexus's own question, undo, notes, recall, recap, spelling (conversation.kind).
        from .conversation import kind as conversation_kind
        kind=conversation_kind(memory,text,catalog or ()) if memory is not None else None
        if kind is None and joke_asked(text):kind='joke'
        if kind is None:return None
    if warnings and kind not in READ_ONLY:return None
    return kind
