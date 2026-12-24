"""Questions about the ship right now: "is my landing gear up?", "are my doors locked?", "how fast am I going?".

Answered straight from the latest fresh telemetry frame, without the AI model (owner request 2026-12-22). Read-only: this
module cannot send anything, and Window answers these questions before any action matching runs, so a question can never
become a command ("are my doors locked?" next to "lock my doors").

The official schema leaves a false switch or a zero reading out of the frame (proto3), as long as the group around it was
sent. project() fills those in from the SDK 5.0.4 definition, so "lights off" and "standing still" are known states and not
"not reported" (flight_fields.DEFINITE does the same for the shared readings that alerts and displays use). A group the ship did not send stays unknown and is said to be. Doors are one combined state, not per hatch.
"""
import math
import re

POWER={'power_powerplants':'power plant','power_engines':'engines','power_weapons':'weapons','power_coolers':'coolers','power_life_support':'life support',
       'power_gravity_generators':'gravity generator','power_sensors':'radar','power_shield_generators':'shield generators','power_shield_emitters':'shield emitters'}
SETTINGS={'ifcs_coupled':'coupled mode','ifcs_esp':'aim assist (ESP)','ifcs_gravity_compensation':'gravity compensation','ifcs_g_safe':'G-safe','ifcs_cruise_mode':'cruise control',
          'ifcs_speed_limiter':'the speed limiter','ifcs_proximity_assist':'proximity assist','ifcs_stability':'stability assist','night_vision':'night vision'}
INSTRUMENTS=('speed','vertical_speed_indicator','heading')
GEAR={'DEPLOYED':('down',''),'RETRACTED':('up',''),'DEPLOYING':('','on its way down'),'RETRACTING':('','on its way up')}
MODES={'VEHICLE_MASTER_MODE_NAVIGATION':('nav','NAV mode'),'VEHICLE_MASTER_MODE_SCM':('scm','SCM mode'),'VEHICLE_MASTER_MODE_STEALTH':('stealth','stealth mode')}


def number(value,high=1e12):
    return value if type(value) in (int,float) and math.isfinite(value) and abs(value)<=high else None


def project(frame,present):
    """{'ship_state': readings} with documented defaults filled in, or {} when the player controls no vehicle."""
    ship=present(frame,'vehicle.state')
    if ship is None:return {}
    # Only a field this version of the message defines has a default; an unknown one stays unknown.
    def zero(message,key):return (present(message,key) or 0.0) if key in message.DESCRIPTOR.fields_by_name else None
    def flag(message,key):return present(message,key) is True if key in message.DESCRIPTOR.fields_by_name else None
    out={'vehicle_lights_enabled':flag(ship,'lights_enabled')}
    name=present(ship,'name')
    if isinstance(name,str) and 1<=len(' '.join(name.split()))<=80 and name.isprintable():out['ship_name']=' '.join(name.split())
    settings=present(ship,'flight.settings')
    if settings is not None:
        for key in SETTINGS:
            item=present(settings,key) if key.startswith('ifcs_') else None
            if item is not None:out[key]=True if flag(item,'active') else False if flag(item,'enabled') else 'unavailable'
        out['night_vision']=flag(settings,'flight_light_amplification')
    dials=present(ship,'flight.instruments')
    if dials is not None:
        fuel=number(zero(dials,'hydrogen_fuel'),1)
        if fuel is not None and fuel>=0:out['hydrogen_fuel_pct']=round(fuel*100,4)
        for key in INSTRUMENTS:
            value=number(zero(dials,key))
            if value is not None:out[key+'_raw']=value
        current=present(dials,'g_meter')
        if current is not None and (value:=number(zero(current,'current'),1000)) is not None:out['g_force']=value
        boost=present(dials,'boost')
        if boost is not None:
            value=number(zero(boost,'reserves'),1)
            if value is not None and value>=0:out['boost_pct']=round(value*100,1)
    mode=present(ship,'master_mode')
    if mode is not None:out['quantum_spooled']=flag(mode,'spooled')
    out={key:value for key,value in out.items() if value is not None}
    return {'ship_state':out} if out else {}


def full(values):
    """The frame's own values plus the filled-in ones. A value the frame did send always wins."""
    values=values or {};known=values.get('ship_state')
    return {**known,**{k:v for k,v in values.items() if k!='ship_state' and known.get(k)!='unavailable'}} if isinstance(known,dict) else dict(values)


# ---- Understanding the question ----------------------------------------------------------------------------------

OWN=r"(?:(?:the|my|our|your|this|any) )*(?:ship(?:'s|s)? |vehicle(?:'s|s)? )?"
ADV=r"(?:(?:still|currently|all|both|fully|actually|even|really|already|now|properly) )*"
TAIL=r"(?: (?:right now|now|at the moment|currently|yet|already|still|or not|again|at all|please|today))*"
ON=r"(?P<{0}on>(?:turned |switched )?on|up|enabled|active|activated|running|working|engaged|online|powered(?: up| on)?)|(?P<{0}off>(?:turned |switched )?off|down|disabled|inactive|offline|powered (?:down|off)|not (?:on|running|working))"
WORDS={'gear':r"(?P<{0}down>down|deployed|extended|out|lowered)|(?P<{0}up>up|retracted|raised|stowed|in|away)",
       'doors':r"(?P<{0}unlocked>unlocked)|(?P<{0}locked>locked(?: up)?|secured?)|(?P<{0}open>open(?:ed)?|down|lowered)|(?P<{0}closed>closed|shut|up|raised)",
       'hangar':r"(?P<{0}open>open(?:ed)?)|(?P<{0}closed>closed|shut)",'lights':ON,'shields':ON+r"|(?P<{0}full>(?:at )?full(?: strength)?|charged)|(?P<{0}low>low|weak|gone|depleted)|(?P<{0}holding>okay|ok|fine|good|holding(?: up)?)",
       'hull':r"(?P<{0}damaged>damaged|hurt|broken|hit)|(?P<{0}fine>okay|ok|fine|intact|good|undamaged)",
       'quantum_drive':r"(?P<{0}ready>ready)|(?P<{0}spooled>spooled(?: up)?|charged)|(?P<{0}spooling>spooling(?: up)?|charging|aligning|calibrating)|(?P<{0}cooldown>cooling(?: down)?|on cooldown)|"+ON,
       'weapons':ON+r"|(?P<{0}ready>ready(?: to fire)?|armed|hot)",
       'vtol':r"(?P<{0}down>on|down|deployed|engaged|active)|(?P<{0}up>off|up|retracted|disengaged|inactive)"}
SUBJECTS=(('hangar',r"hangar(?: bay)?(?: doors?)?"),
          ('gear',r"(?:landing )?gears?|landing (?:legs|struts|skids)"),
          ('doors',r"(?:(?:cargo|rear|back|front|side|main|entry|entrance|bay|cockpit) )*(?:doors?|ramps?|hatch(?:es)?|airlocks?|canopy|cargo bay|door locks?|locks)"),
          ('lights',r"(?:(?:exterior|external|landing|navigation|nav|running|outside) )?(?:lights?|headlights?)"),
          ('shield_faces',r"(?:(?:front|forward|rear|back|aft|left|right|side) )shields?"),
          ('shields',r"shields?(?: generators?)?"),('hull',r"hull"),
          ('quantum_drive',r"(?:quantum|qt|q)[ -]?drive|quantum"),
          ('quantum_fuel',r"(?:quantum|qt) fuel(?: tanks?)?"),('fuel',r"(?:hydrogen |h2 )?(?:fuel|gas)(?: tanks?)?|hydrogen|fuel tanks?|tanks?"),
          ('power_engines',r"engines?|thrusters?|main engines"),('weapons',r"weapons?|guns?"),('power_coolers',r"coolers?|cooling"),
          ('power_life_support',r"life support"),('power_gravity_generators',r"(?:artificial )?gravity(?: generators?)?"),
          ('power_sensors',r"radar|sensors?|scanners?"),('power',r"power(?: ?plants?)?|reactors?"),
          ('vtol',r"vtol(?: thrusters?| mode)?"),('gimbals',r"gimbals?(?: lock)?"),
          ('ifcs_coupled',r"coupled mode|coupling"),('decoupled',r"decoupled(?: mode)?"),('ifcs_esp',r"esp|aim assist"),('ifcs_gravity_compensation',r"gravity comp(?:ensation)?"),
          ('ifcs_g_safe',r"g[- ]?safe(?:ty)?"),('ifcs_cruise_mode',r"cruise(?: control| mode)?"),('ifcs_speed_limiter',r"speed limiter|limiter"),
          ('ifcs_proximity_assist',r"proximity assist"),('ifcs_stability',r"stability assist"),
          ('night_vision',r"night vision|light amplification"),('proximity',r"proximity (?:warning|alert|light|alarm)"),('missile',r"missile (?:warning|alert|light|alarm)"),
          ('speed',r"(?:current |air ?)?(?:speed|velocity)"),('altitude',r"(?:current )?(?:radar )?(?:altitude|height)"),('heading',r"(?:current |compass )?heading|bearing"),
          ('climb',r"(?:vertical speed|(?:rate of |climb |descent )(?:climb|descent|rate))"),('boost',r"boost(?: fuel| reserves?| tank)?|afterburner(?: fuel)?"),
          ('g_force',r"g[- ]?(?:forces?|load|meter)|gs"),('mode',r"(?:flight|master) mode"),
          ('countermeasures',r"counter ?measures?"),('decoys',r"decoys?|flares?"),('noise',r"noise|chaff"),
          ('warnings',r"warning lights?|warnings?|alarms?"),
          ('unknown',r"tractor beam|mining (?:laser|head)|autopilot|turrets?|self[- ]?destruct|ammo|ammunition|temperature"))
# Settled wordings that don't follow "is my X Y". The named group is the state asked about.
PHRASES=tuple((topic,re.compile(r'(?:'+pattern+r')'+TAIL)) for topic,pattern in (
    ('speed',r"how (?:fast|quick) (?:am i|are we|is (?:my|the) ship|is this ship) (?:going|flying|moving|travell?ing)"),
    ('altitude',r"how high (?:up )?(?:am i|are we)|how far (?:(?:am i|are we) )?(?:off|above|from) the ground(?: am i| are we)?"),
    ('heading',r"(?:which way|what direction|which direction) (?:am i|are we|is (?:my|the) ship) (?:facing|heading|flying|pointing|going)"),
    ('climb',r"(?:am i|are we) (?:(?P<climbing>climbing|going up)|(?P<descending>descending|falling|going down|dropping|losing altitude))"),
    ('landed',r"(?:am i|are we|is (?:my|the) ship) "+ADV+r"(?:(?P<landed>landed|on the ground|parked|touched down)|(?P<flying>airborne|flying|in the air|off the ground))|(?:have i|have we|did i|did we) (?P<landed2>land(?:ed)?|touch(?:ed)? down)"),
    ('mode',r"(?:what|which) (?:flight |master )?mode (?:am i|are we|is (?:my|the) ship) (?:in|on)|(?:am i|are we|is (?:my|the) ship) "+ADV+r"(?:in|on) (?:(?P<nav>nav(?:igation)?)|(?P<scm>scm)|(?P<stealth>stealth))(?: mode)?"),
    ('coupled',r"(?:am i|are we|is (?:my|the) ship) "+ADV+r"(?:in )?(?:(?P<off>decoupled)|(?P<on>coupled))(?: mode)?"),
    ('quantum',r"(?:am i|are we|is (?:my|the) ship) "+ADV+r"(?:in|on|doing) (?P<traveling>quantum(?: travel| jump)?)|(?:am i|are we|is (?:my|the) ship) "+ADV+r"(?:(?P<spooling>spooling(?: up)?)|(?P<spooled>spooled(?: up)?))"),
    ('missile',r"(?:is there|are there|is|are|any|do i have) (?:(?:a|an|any) )?(?:incoming )?missiles?(?: (?:incoming|coming|inbound|tracking(?: me| us)?|locked(?: on)?(?: to)?(?: me| us)?|on me|after me))?|have i got a missile (?:on|after) me"),
    ('targeted',r"(?:am i|are we|is (?:my|the) ship) (?:being )?(?:locked on(?: to)?|targeted|tracked)|(?:am i|are we) (?:being )?locked|(?:is|are) (?:anyone|someone|somebody|anybody|something|anything|they|he|she) (?:locked on(?:to| to)?|locking(?: on)?(?: to)?|targeting|tracking|aiming at) (?:me|us|my ship)"),
    ('doors',r"is (?:my|the) ship "+ADV+r"(?:(?P<locked>locked(?: up)?)|(?P<unlocked>unlocked)|(?P<open>open)|(?P<closed>closed))|(?:did|have) (?:i|we) (?:forget|forgotten) to (?:(?P<unlocked2>lock)|(?P<open2>close|shut)) (?:my |the |our )?(?:ship|doors?|ramps?|hatch(?:es)?)"),
    ('gear',r"(?:did|have) (?:i|we) (?:already )?(?:put|pull(?:ed)?|bring|brought) (?:my |the |our )?(?:landing )?gear (?:(?P<up>up)|(?P<down>down))|(?:did|have) (?:i|we) (?:forget|forgotten) to (?:(?P<down2>raise|retract)|(?P<up2>lower|deploy)) (?:my |the |our )?(?:landing )?gear"),
    ('power',r"does (?:my|the) ship have (?P<on>power)|is (?:my|the) ship "+ADV+r"(?:(?P<on2>(?:turned |switched |powered )?on|powered(?: up)?|running)|(?P<off>(?:turned |switched |powered )?(?:off|down)))"),
    ('proximity',r"(?:am i|are we|is (?:my|the) ship) (?:(?:too |getting (?:too )?)?close to (?:something|anything|a wall|the wall|the ground|an asteroid|a rock)|about to (?:hit|crash)(?: into)?(?: (?:something|anything|a wall|the ground))?)|is (?:there )?(?:anything|something) (?:too )?(?:close|near|close to|near to)(?: me| us| my ship| the ship)?"),
    ('warnings',r"(?:are there |do i have |have i got )?any (?:warnings?(?: lights?)?|alarms?|ship problems)(?: on| lit| showing)?|what warning(?:s|(?: lights?)) (?:are on|are lit|do i have|is on)|is (?:anything|something) (?:wrong|broken|damaged)(?: (?:with|on|in) (?:my|the) ship)|is everything (?:ok|okay|fine|working|alright|good) (?:with|on) (?:my|the) ship"),
    ('heat',r"(?:am i|are we|is (?:my|the) ship) (?:overheating|too hot|running hot)|(?:how hot|what temperature) is (?:my|the) ship"),
    ('hull',r"is (?:my|the|this) ship (?:badly |still |very )?(?:(?P<damaged>damaged|hurt|broken)|(?P<fine>okay|ok|fine|intact|undamaged))|how (?:badly )?(?:damaged|bad) is (?:my|the) (?:ship|hull)|how much (?:hull|health) (?:do i have|does my ship have|is)(?: left)?|how much damage (?:do i have|have i taken|has my ship taken)"),
    ('shields',r"how much shields? (?:do i have|have i got|is)(?: left)?|do i (?:still )?have (?:any )?(?P<on>shields?)(?: left)?|have i (?:lost|got) (?:my )?shields"),
    ('quantum_fuel',r"how much (?:quantum|qt) fuel (?:(?:do|have) (?:i|we)(?: have| got)?|does (?:my|the) ship have|is|is there)(?: (?:left|in the tank))?|(?:am i|are we) (?:running |getting )?(?:(?P<low>low on)|(?P<empty>out of)) (?:quantum|qt) fuel|do i have (?:enough|any) (?:quantum|qt) fuel(?: left)?"),
    ('fuel',r"how much (?:hydrogen |h2 )?(?:fuel|gas|hydrogen) (?:(?:do|have) (?:i|we)(?: have| got)?|does (?:my|the) ship have|is|is there)(?: (?:left|in the tank))?|(?:am i|are we) (?:running |getting )?(?:(?P<low>low on)|(?P<empty>out of)) (?:hydrogen |h2 )?(?:fuel|gas|hydrogen)|do i have (?:enough|any) (?:hydrogen |h2 )?(?:fuel|gas|hydrogen)(?: left)?|is my (?:fuel )?tank (?:(?P<full>full)|(?P<empty2>empty))|do i need (?:to (?:refuel|get (?:gas|fuel))|fuel|gas)"),
    ('boost',r"how much (?:boost|afterburner)(?: fuel)? (?:do i have|have i got|is)(?: left)?|(?:am i|are we) (?:(?P<low>low on)|(?P<empty>out of)) boost"),
    ('g_force',r"how many (?:gs|g's|g) (?:am i|are we) (?:pulling|at|taking)"),
    ('power_pips',r"(?:what(?:'s| does| is)|how(?:'s| is| does)) (?:my|the|our) (?:power (?:management|distribution|allocation|set ?up|split|triangle)|(?:power )?(?:pips|blocks|ticks))(?: (?:look(?:ing)?(?: like)?|at|set(?: to)?|doing))?"
                  r"|where (?:are|is) (?:my|the|our) (?:power )?(?:pips|blocks|ticks)|(?:what|which) (?:power )?(?:pips|blocks|ticks) are (?:on|where)|how many (?:power )?(?:pips|blocks|ticks)(?: (?:do i have|have i got|are))?(?: (?:on|left|where|in (?:my |the )?(?:shields|weapons|engines|thrusters)))?"
                  r"|(?:what(?:'s| is)|how(?:'s| is)) (?:my|the) power(?: (?:looking|look like|set to|at))?|where is (?:my|the|our) power(?: going)?"),
    ('ship',r"(?:what|which) (?:ship|vehicle) (?:am i|are we) (?:in|flying|driving|sitting in)|what ship is this|what am i flying"),
    ('countermeasures',r"how many counter ?measures (?:do i have|have i got|are)(?: left)?|do i have (?:any )?counter ?measures(?: left)?|any counter ?measures left"),
    ('decoys',r"how many (?:decoys|flares) (?:do i have|have i got|are)(?: (?:left|there))?|do i have (?:any )?(?:decoys|flares)(?: left)?|any (?:decoys|flares) left|am i out of (?:decoys|flares)"),
    ('noise',r"how (?:many|much) (?:noise|chaff) (?:do i have|have i got|is)(?: (?:left|there))?|do i have (?:any )?(?:noise|chaff)(?: left)?|any chaff left|am i out of (?:noise|chaff)"),
    ('unknown_missiles',r"how many (?:missiles|torpedo(?:e)?s|bombs|rockets) (?:do i have|have i got|are)(?: (?:left|there))?|do i have (?:any )?(?:missiles|torpedo(?:e)?s|bombs) left"),
    ('unknown_ammo',r"how much (?:ammo|ammunition) (?:do i have|have i got|is)(?: left)?|(?:am i|are we) (?:low on|out of) (?:ammo|ammunition)|do i have (?:any |enough )?(?:ammo|ammunition)(?: left)?")))
ASK=re.compile(r"^(?:(?:please|can you|could you|would you|will you|do you know|i want to know|i need to know|let me know|tell me|check(?: and tell me| to see| and see)?|see) )+(?P<if>if |whether )?(?=\S)")
# "I can't tell if my lights are on or not": said as a statement, but it asks.
UNSURE=re.compile(r"^(?:i (?:can(?:'t|not|t)|can not|couldn't) (?:tell|see|remember|work out|figure out)|i(?:'m| am) not sure|not sure|i (?:don't|dont|do not) know|i wonder|i forgot) (?:if|whether) (?=\S)")
DID=(('gear',r"(?P<down>lower|deploy|extend|drop|put down)|(?P<up>raise|retract|stow|pull up|put up|put away)"),
     ('doors',r"(?P<locked>lock(?: up)?)|(?P<unlocked>unlock)|(?P<closed>close|shut)|(?P<open>open)"),
     ('switch',r"(?P<on>turn on|switch on|power on|power up|enable)|(?P<off>turn off|switch off|shut off|power off|power down|disable)"))


def _switchable(topic):return topic in ('lights','shields','weapons','power') or topic.startswith(('power_','ifcs_'))


def _build():
    rules=[]
    for topic,subject in SUBJECTS:
        state=lambda prefix,t=topic:WORDS.get(t,ON).format(prefix)
        own=OWN+'(?:'+subject+')'
        rules+=[(topic,'ask',re.compile(p+TAIL)) for p in (
            r"(?:is|are|was|were|isn't|aren't) "+own+' '+ADV+'(?:'+state('a')+')(?: (?:or|and) (?:not|'+state('b')+'))?',
            r"(?:did|have|has) (?:i|we) (?:leave|left|forget|kept|keep|got|get|have) "+own+' '+ADV+'(?:'+state('a')+')',
            r"do (?:i|we) (?:still )?have "+own+' '+ADV+'(?:'+state('a')+')')]
        rules.append((topic,'if',re.compile(own+r" (?:is|are) "+ADV+'(?:'+state('a')+')(?: or (?:not|'+state('b')+'))?'+TAIL)))
        rules.append((topic,'fragment',re.compile(own+' '+ADV+'(?:'+state('a')+')'+TAIL)))
        # "What is my boost at" is a reading; "what is boost" asks what it means and belongs to the knowledge answers.
        bare='' if topic in ('speed','altitude','heading','climb','warnings') else r"(?=.*\b(?:my|our|your|this) |.* (?:status|state|levels?|at|doing|looking|percentage|reading)\b)"
        rules.append((topic,'ask',re.compile(r"(?=how(?:'s| is| are|'re) |"+(bare or '.')+r")"
            r"(?:what's|what is|what are|what're|how's|how is|how are|how're|how about|what about) "+ADV+own+r"(?: (?:status|state|level|levels|setting|position|reading|at|doing|looking|look|like|set to|holding(?: up)?|percentage))*"+TAIL)))
        rules.append((topic,'ask',re.compile(r"(?:what's|what is) the (?:status|state|level|position) of "+own+TAIL)))
        rules.append((topic,'ask',re.compile(r"what (?:state|position) (?:is|are) "+own+r"(?: in)?"+TAIL)))
        rules.append((topic,'ask',re.compile(r"(?:(?:give me|report|read me|show me) )?"+own+r" (?:status|state|levels?|report|reading|percentage|position)"+TAIL)))
        rules.append((topic,'check',re.compile(own+TAIL)))
        verbs=next((v for t,v in DID if t==topic or t=='switch' and _switchable(topic)),None)
        if verbs:
            rules.append((topic,'ask',re.compile(r"(?:did|have) (?:i|we) (?:already )?(?:"+re.sub(r"\b(lock|unlock|close|open|lower|deploy|extend|drop|raise|retract|stow|enable|disable)\b(?!>)",r"\1(?:p?e?d)?",verbs)+") "+own+TAIL)))
            if verbs is DID[2][1]:rules.append((topic,'ask',re.compile(r"(?:did|have) (?:i|we) (?:already )?(?:turn(?:ed)?|switch(?:ed)?|shut) "+own+r" (?:(?P<on>on)|(?P<off>off))"+TAIL)))
    return tuple(rules)


RULES=_build()
SKIP=('hangar',)
# "Check the gear" names the thing to look at; a bare "tell me lights" or "check quantum" is too loose to claim.
CHECKABLE=('gear','doors','lights','shields','hull','fuel','quantum_fuel','quantum_drive','weapons','warnings','power','speed','altitude','heading')


def parse(text):
    """{'topic','word'} for a question about the player's own ship right now, else None. Pure; never matches an instruction."""
    from .voice_request import folded
    if not isinstance(text,str) or not 3<=len(text.strip())<=160 or text.strip().startswith('/'):return None
    phrase,_=folded(text)
    if not phrase or any(c in phrase for c in '/;|'):return None
    if re.fullmatch(r"(?:tell me|give me|read me) (?:my|our) (?:current )?(?:speed|altitude|heading|fuel level|shield level|hull level)",phrase):phrase='what is '+phrase.split(' ',2)[2]
    marked=text.strip().endswith('?');lead=ASK.match(phrase);forms={'ask'};body=phrase
    unsure=UNSURE.match(phrase)
    if unsure:body=phrase[unsure.end():];forms.add('if');lead=None
    elif lead:
        body=phrase[lead.end():]
        if lead['if']:forms.add('if')
        elif re.search(r'\b(?:check|see)\b',lead[0]):forms.add('check')
    # "Doors locked?" is a question only with its question mark; without one it may be the player's own command phrase.
    if marked and not lead:forms|={'fragment','check'}
    for topic,pattern in PHRASES:
        found=pattern.fullmatch(body)
        if found:return {'topic':topic,'word':_word(found)}
    for topic,form,pattern in RULES:
        if form not in forms or form=='check' and topic not in CHECKABLE:continue
        found=pattern.fullmatch(body)
        if found:
            if form=='ask' and topic in ('warnings','unknown') and re.match(r'(?:what|how) about ',body):continue
            return {'topic':topic,'word':_word(found),'side':next((s for w,s in SIDES if re.search(r'\b'+w+r'\b',body)),None) if topic=='shield_faces' else 'one' if topic=='doors' and ONE_DOOR.search(body) else None}
    return None


def asks(text):
    """True when text is a question about the ship's state. The action matchers refuse such text."""
    return parse(text) is not None


# What a "yes" runs after a short phrase. Full commands, so they go through the ordinary action path and its limits.
OFFERS={('gear','up'):('raise the landing gear','Do you want it up?'),('gear','down'):('lower the landing gear','Do you want it down?'),
        ('doors','locked'):('lock the doors','Do you want them locked?'),('doors','unlocked'):('unlock the doors','Do you want them unlocked?'),
        ('doors','open'):('open the doors','Do you want them open?'),('doors','closed'):('close the doors','Do you want them closed?'),
        ('lights','on'):('turn on the lights','Do you want them on?'),('lights','off'):('turn off the lights','Do you want them off?')}


def short_phrase(text):
    """The parsed "gear up" / "doors locked" when that is the whole text, else None. Said aloud it may be a question or a
    command: the question mark is only the speech model's guess, so it never decides whether something moves."""
    from .voice_request import folded
    if not isinstance(text,str) or not 3<=len(text.strip())<=60 or text.strip().startswith('/'):return None
    phrase,_=folded(text)
    if any(c in phrase for c in '/;|'):return None
    for topic,form,pattern in RULES:
        found=pattern.fullmatch(phrase) if form=='fragment' and topic in ('gear','doors','lights') else None
        if found and (topic,_word(found)) in OFFERS:return {'topic':topic,'word':_word(found)}
    return None


def short_reply(text,values,fresh,status='not connected'):
    """(reply, command a "yes" should run or None) for a short phrase: says how things are, and asks before changing them."""
    asked=short_phrase(text)
    if asked is None:return None
    from .telemetry_preflight import in_ship
    topic,word=asked['topic'],asked['word']
    if not fresh or not values or not isinstance(values.get('ship_state'),dict) and not in_ship(values):return answer('check the '+topic,values,fresh,status),None
    known,said=read(topic,full(values),word);said=said[:1].upper()+said[1:]+'.'
    if known is not None and (word in known or not known):return said,None   # already so, or on its way
    command,question=OFFERS[topic,word]
    return said+' '+question,command


def _word(found):
    if re.search(r' (?:and|or) (?!not\b)',found[0]):return None   # "up or down?" and "open and locked?" have no single yes or no
    for name,value in found.groupdict().items():
        if value:
            name=re.sub(r'\d$','',name)
            return name[1:] if name[:1] in 'ab' and name[1:] in KNOWN else name
    return None


ONE_DOOR=re.compile(r'\b(?:cargo|rear|back|front|side|entrance|bay|cockpit|ramps?|hatch(?:es)?|airlocks?|canopy)\b')
KNOWN={'on','off','up','down','open','closed','locked','unlocked','full','low','damaged','fine','ready','spooled','spooling','cooldown','holding'}
SIDES=(('front','front'),('forward','front'),('rear','back'),('back','back'),('aft','back'),('left','left'),('right','right'),('side','left'))


# ---- Answering ---------------------------------------------------------------------------------------------------

def percent(values,key):
    value=number(values.get(key),100)
    return value if value is not None and value>=0 else None


def spoken_pct(value):return ('less than 1' if 0<value<1 else f'{value:.0f}')+' percent'


def lit(values,name):
    """True/False for a warning light, None when it is not reported."""
    state=values.get('warning_'+name)
    if not isinstance(state,str):return None
    return '_MAJOR_' in state or '_MINOR_' in state


def distance(metres):
    return f'{metres:,.0f} meters' if metres<10000 else f'{metres/1000:,.1f} kilometers'


def switch(on,label,plural=False):
    """(states that hold, sentence) for something that is on or off."""
    if on is None:return None,f"Your ship isn't reporting {label} right now"
    return {'on' if on else 'off'},f"{label} {'are' if plural else 'is'} {'on' if on else 'off'}"


def _gear(v):
    state=GEAR.get(str(v.get('landing_gear') or '').rsplit('_',1)[-1])
    if state is None:return None,"This ship isn't reporting its landing gear"
    return {state[0]} if state[0] else set(),'your landing gear is '+(state[0] or state[1])


def _doors(v,word):
    opened={'DOOR_OPEN_STATE_OPENED':'open','DOOR_OPEN_STATE_CLOSED':'closed'}.get(v.get('door_open_state'))
    lock={'DOOR_LOCK_STATE_LOCKED':'locked','DOOR_LOCK_STATE_UNLOCKED':'unlocked'}.get(v.get('door_lock_state'))
    if opened is None and lock is None:return None,"This ship isn't reporting its doors"
    # What was asked about comes first; a part that is not reported is said, never guessed.
    if word in ('locked','unlocked') and lock is None:return None,f"Your ship isn't reporting the door locks. The doors are {opened}"
    if word in ('open','closed') and opened is None:return None,f"Your ship isn't reporting whether the doors are open. They are {lock}"
    parts=[lock,opened] if word in ('locked','unlocked') else [opened,lock]
    return {p for p in parts if p},'your doors are '+' and '.join(p for p in parts if p)


def _shields(v):
    level=percent(v,'shield_pct');power=[v.get('power_shield_generators'),v.get('power_shield_emitters')]
    if False in power:return {'off','low'},'your shields are switched off'+(f', with {spoken_pct(level)} left' if level else '')
    if level is None:return None,"This ship isn't reporting any shields"
    if level==0:return {'off','low'},'your shields are down'
    return {'on'}|({'full'} if level>=99.5 else set())|({'low'} if level<35 else {'holding'}),f'your shields are at {spoken_pct(level)}'


def _tank(v,key,label):
    level=percent(v,key)
    if level is None:return None,f"This ship isn't reporting any {label}"
    return ({'low'} if level<25 else set())|({'empty','low'} if level==0 else set())|({'full'} if level>=99.5 else set()),f'your {label} is at {spoken_pct(level)}'


def _hull(v):
    level=percent(v,'hull_pct')
    if level is None:return None,"This ship isn't reporting its hull"
    return {'fine'} if level>=99.5 else {'damaged'},f'your hull is at {spoken_pct(level)}'


def _quantum(v,word):
    state=v.get('qt_state')
    if state not in ('off','idle','aligning','traveling','cooldown'):return None,"This ship isn't reporting a quantum drive"
    where=f" to {v['qt_destination']}" if isinstance(v.get('qt_destination'),str) else ''
    if state=='traveling':
        eta=number(v.get('qt_eta_s'),604800)
        return {'traveling','on'},f'you are in quantum travel{where}'+(f', {eta:.0f} seconds out' if eta is not None else '')
    if state=='aligning':
        spool=percent(v,'qt_spool_pct');aim=percent(v,'qt_calibration_pct');done=spool is not None and spool>=99.5
        return {'spooling','on'}|({'spooled'} if done else set())|({'ready'} if done and (aim or 0)>=99.5 else set()),f'your quantum drive is lining up a jump{where}'+(f': spool {spoken_pct(spool)}' if spool is not None else '')+(f', calibration {spoken_pct(aim)}' if spool is not None and aim is not None else '')
    if state=='off':return {'off'},'your quantum drive is off'
    if state=='cooldown':return {'cooldown','on'},'your quantum drive is cooling down after the last jump'
    # Idle is "ready, no travel in progress"; whether it has spooled is only known while a jump is lined up.
    return {'on','ready'} if word!='spooling' else {'on'},'your quantum drive is on and ready, with no jump under way'


def _power(v):
    on=v.get('power_powerplants');off=[label for key,label in POWER.items() if v.get(key) is False and key!='power_powerplants']
    if on is None:return None,"This ship isn't reporting its power"
    if not on:return {'off'},'your power plant is off'
    return {'on'},'your power plant is on'+(', with '+join(off)+' off' if off else ', and every system is powered' if all(v.get(k) is True for k in POWER) else '')


def join(items):return items[0] if len(items)==1 else ', '.join(items[:-1])+' and '+items[-1] if items else ''


def _count(v,key,label):
    amount=v.get(key)
    if type(amount) is not int:return None,f"This ship isn't reporting any {label}"
    return set(),f'you have {amount} {label} left' if amount else f'you have no {label} left'


def _warnings(v):
    from .flight_fields import ANNUNCIATORS
    states={name:lit(v,name) for name in ANNUNCIATORS.values()}
    on=[name.replace('_',' ') for name,state in states.items() if state]
    if all(s is None for s in states.values()):return None,"This ship isn't reporting its warning lights"
    return {'on' if on else 'off'},'the '+join(on)+(' warning lights are on' if len(on)>1 else ' warning light is on') if on else 'no warning lights are on'


def _light(v,name,yes,no):
    state=lit(v,name)
    if state is None:return None,f"This ship isn't reporting its {name} warning light"
    return {'on' if state else 'off'},yes if state else no


SPACE='I only get readings while you are at the controls'
NO_AMMO="Your ship doesn't report ammunition to me, so check the weapons screen"


def read(topic,v,word=None,side=None):
    """(set of states that hold or None when unknown, sentence without its capital or full stop)."""
    if topic=='gear':return _gear(v)
    if topic=='doors':return _doors(v,word)
    if topic=='lights':return switch(v.get('vehicle_lights_enabled'),'your exterior lights',True)
    if topic=='shields':return _shields(v)
    if topic=='shield_faces':
        from .combat_watch import FACE_FIELDS
        level=percent(v,FACE_FIELDS[('front','back','left','right').index(side or 'front')]);label=side or 'front'
        if level is None:
            known,text=_shields(v);return None,f"This ship doesn't report a separate {label} shield"+('; '+text if known is not None else '')
        return {'on' if level else 'off'},f'your {label} shield is at {spoken_pct(level)}'
    if topic=='hull':return _hull(v)
    if topic=='fuel':
        known,text=_tank(v,'hydrogen_fuel_pct','hydrogen fuel');also,quantum=_tank(v,'quantum_fuel_pct','quantum fuel')
        if known is None or also is None:return known,text
        return known&also|(known|also)&{'low'},text+', and '+quantum   # "low" when either is; "full" or "empty" only when both are
    if topic=='quantum_fuel':return _tank(v,'quantum_fuel_pct','quantum fuel')
    if topic in ('quantum_drive','quantum'):return _quantum(v,word)
    if topic=='power':return _power(v)
    if topic=='power_pips':
        on=[label for key,label in POWER.items() if v.get(key) is True];off=[label for key,label in POWER.items() if v.get(key) is False]
        if not on and not off:return None,"The game doesn't tell me how many pips are where, and this ship isn't reporting which systems are powered"
        return None,"The game doesn't tell me how many pips are where, only which systems are powered. "+'. '.join(p for p in (on and 'On: '+join(on),off and 'Off: '+join(off)) if p)
    if topic=='weapons':
        known,text=switch(v.get('power_weapons'),'your weapons',True);ready,total=v.get('weapon_ready_reported'),v.get('weapon_entries_reported')
        if type(ready) is int and type(total) is int and known!={'off'}:
            return (known or set())|({'ready'} if ready==total else set()),(text+', and ' if known else '')+('all of them are ready' if ready==total else f'{ready} of {total} are ready' if ready else 'none of them are ready')+' to fire'
        return known,text
    if topic in POWER:
        plural=topic in ('power_engines','power_coolers')
        return switch(v.get(topic),'your '+POWER[topic],plural)
    if topic in ('coupled','ifcs_coupled','decoupled'):
        on=v.get('ifcs_coupled')
        if on is None:return None,"This ship isn't reporting its flight mode"
        return {'on' if on is (topic!='decoupled') else 'off'},'you are flying '+('coupled' if on else 'decoupled')
    if v.get(topic)=='unavailable':return {'off'},SETTINGS[topic]+" isn't available on this ship right now"
    if topic in SETTINGS:return switch(v.get(topic),SETTINGS[topic])
    if topic=='gimbals':return None,"Your ship doesn't tell me about its gimbals"
    if topic=='vtol':
        state=GEAR.get(str(v.get('vtol') or '').rsplit('_',1)[-1])
        if state is None:return None,"This ship isn't reporting any VTOL thrusters"
        return {state[0]} if state[0] else set(),'your VTOL thrusters are '+({'down':'in VTOL position','up':'in normal flight position'}.get(state[0]) or 'turning')
    if topic=='landed':
        on=v.get('landed')
        return (None,"Your ship isn't telling me whether it has landed") if on is None else ({'landed'} if on else {'flying'},'you are '+('landed' if on else 'not landed'))
    if topic=='mode':
        mode=MODES.get(v.get('master_mode'))
        if mode is None:return None,"This ship isn't reporting its flight mode"
        return {mode[0]},'you are in '+mode[1]+(', still switching over' if v.get('quantum_spooled') is False else '')
    if topic=='speed':
        speed=number(v.get('speed_raw'),1e9)
        return (None,"Your ship isn't reporting its speed") if speed is None else (set(),'you are standing still' if abs(speed)<.5 else f'you are doing {abs(speed):,.0f} meters per second')
    if topic=='altitude':
        ground,sea=number(v.get('radar_altitude_raw')),number(v.get('altitude_raw'))
        if v.get('landed') is True:return set(),'you are on the ground'
        if ground is None or ground<=0:return (set(),f'you are at {distance(sea)}, measured from sea level') if sea is not None else (None,'I have no altitude reading. Your ship only gives one near the ground')
        return set(),f'you are {distance(ground)} above the ground'
    if topic=='climb':
        rate=number(v.get('vertical_speed_indicator_raw'),1e7)
        if rate is None:return None,"Your ship isn't reporting its climb rate"
        return (set(),'you are holding your height') if abs(rate)<1 else ({'climbing' if rate>0 else 'descending'},f'you are {"climbing" if rate>0 else "descending"} at {abs(rate):,.0f} meters per second')
    if topic=='heading':
        heading=number(v.get('heading_raw'),360)
        return (None,"Your ship isn't reporting a heading") if heading is None else (set(),f'your heading is {round(heading)%360} degrees')
    if topic=='boost':return _tank(v,'boost_pct','boost reserve')
    if topic=='g_force':
        force=number(v.get('g_force'),1000)
        return (None,"Your ship isn't reporting its G-meter") if force is None else (set(),f'you are pulling {force:.1f} G')
    if topic=='ship':
        name=v.get('ship_name') or (v['ship_class'].replace('_',' ') if isinstance(v.get('ship_class'),str) else None)
        return (None,"Your ship isn't giving me its name") if not name else (set(),'you are in the '+name)
    if topic=='countermeasures':
        parts=[f'{v[key]} {label}' for key,label in (('decoy_amount','decoys'),('noise_amount','noise charges')) if type(v.get(key)) is int]
        return (set(),'you have '+join(parts)+' left') if parts else (None,"This ship isn't reporting any countermeasures")
    if topic in ('decoys','noise'):return _count(v,'decoy_amount' if topic=='decoys' else 'noise_amount','decoys' if topic=='decoys' else 'noise charges')
    if topic=='warnings':return _warnings(v)
    if topic=='missile':return _light(v,'missile','your missile warning is on, so one is after you','your missile warning is off')
    if topic=='targeted':
        state=lit(v,'missile')
        return None,"I can't see who is targeting you"+('' if state is None else ', but your missile warning is '+('on' if state else 'off'))
    if topic=='proximity':return _light(v,'proximity','your proximity warning is on. Something is very close','your proximity warning is off')
    if topic=='heat':
        state=lit(v,'cooling')
        return None,"Your ship doesn't give me a temperature"+('' if state is None else ', but the cooling warning light is '+('on' if state else 'off'))
    if topic=='hangar':return None,"I can't see the hangar doors, only the doors on your ship"
    if topic=='unknown_missiles':return None,"Your ship doesn't tell me how many missiles are left, so check the missile screen"
    if topic=='unknown_ammo':return None,NO_AMMO
    return None,"Your ship doesn't report that to me"


# A state that rules another one out, so "is it up?" can be answered with a plain no.
AGAINST={'up':{'down'},'down':{'up'},'open':{'closed'},'closed':{'open'},'locked':{'unlocked'},'unlocked':{'locked'},'on':{'off'},'off':{'on'},'damaged':{'fine'},'fine':{'damaged'},
         'landed':{'flying'},'flying':{'landed'},'climbing':{'descending'},'descending':{'climbing'},'nav':{'scm','stealth'},'scm':{'nav','stealth'},'stealth':{'nav','scm'}}
MEASURED=('full','low','holding','empty','ready','spooled','spooling','cooldown','traveling')   # known either way once there is a reading


def verdict(known,word):
    if known is None or word is None:return ''
    if word in known:return 'Yes, '
    return 'No, ' if known&AGAINST.get(word,set()) or word in MEASURED else ''


def answer(text,values,fresh,status='not connected'):
    """A short reply for a ship-state question, or None when text isn't one."""
    asked=parse(text)
    if asked is None:return None
    topic,word=asked['topic'],asked['word']
    from .telemetry_preflight import in_ship
    # These never depend on a reading.
    fixed=topic in ('hangar','unknown','unknown_missiles','unknown_ammo','gimbals')
    if not fixed:
        if not fresh or not values:
            return f"I have no live telemetry right now ({str(status).strip().rstrip('.')}), so I can't tell. Connect official game telemetry in Operations, then ask again."
        if not isinstance(values.get('ship_state'),dict) and not in_ship(values):return f"I can't see a ship right now. {SPACE}."
    known,said=read(topic,full(values),word,asked.get('side'))
    if topic=='doors' and known is not None and asked.get('side')=='one':said+='. Your ship reports all its doors together, not one by one'
    lead=verdict(known,word)
    return (lead+said if lead else said[:1].upper()+said[1:])+'.'
