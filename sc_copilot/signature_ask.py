"""Stealth and signatures in plain words: "how do I stay hidden?", "how stealthy is my ship?", "what is EM signature?".

Built for a pilot who is new to combat (owner request 2026-12-21). Numbers come from the saved Wiki ship records: factory
loadout, everything powered, so the live HUD reading differs. The official telemetry (SDK 5.0.4) has no signature, detection or
contact field; it only says which systems are switched on, so that is all the live part uses, and a missing state is never
guessed. No detection distance is given: no current published formula was found. Read-only: nothing is sent to the game.

What the records support (checked 2026-12-21 on all 311 Wiki vehicles, 4.10.3 data; the Wiki had no 5.0 data yet):
- em_groups_<state> add up to em_<state> on every ship, with the hull's signal multiplier already applied.
- Power plant EM is em_per_segment times the power segments in use, so drawing less power lowers it.
- cross_section 'length', 'width', 'height' read as side, front and top view: an inference from hull shapes (101 of 117
  long ships have length > width), not documented by the Wiki. To be confirmed on the HUD.
Not confirmed for 5.0, and worded that way: what stealth master mode changes, and how much throttle or firing adds to heat (2026 guides
say it does, the thruster records list no heat). One October 2026 guide warns that coolers switched off and on again cause a heat spike.
"""
import re
from .ship_catalog import by_class,number,ships

CHANNELS=('ir','em','cs')
NAMES={'ir':'infrared','em':'electromagnetic','cs':'cross-section'}
MEANING={
    'ir':'Infrared, IR on your HUD, is the heat your ship gives off. Heat-seeking missiles follow it.',
    'em':'Electromagnetic, EM on your HUD, is the electrical noise from everything you have powered: power plants, shields, weapons and radar.',
    'cs':'Cross-section, CS on your HUD, is how big you look to radar from where the other ship is. It comes from your hull and the angle you show, not from power.'}
ACTION={
    'ir':"To lower it, run fewer systems so the coolers have less heat to dump, but leave the coolers themselves on. Pilot guides also say hard throttle and long bursts of fire add heat.",
    'em':"To lower it, switch off what you don't need. Weapons first, then shields if nobody is near.",
    'cs':"You can't switch it off. Show them the thinnest side of your ship and put a rock or a moon between you."}
SIDES={'length':'side','width':'nose','height':'top or belly'}
GROUPS={'PowerPlant':'the power plants','Cooler':'the coolers','Radar':'the radar','Shield':'the shields','WeaponGun':'the guns','QuantumDrive':'the quantum drive',
        'LifeSupportGenerator':'life support','QuantumInterdictionGenerator':'the quantum interdiction gear'}
SWITCHES=(('power_weapons','weapons'),('power_shield_generators','shields'),('power_sensors','radar'))

WHICH=(('ir',re.compile(r"\binfra-?\s?red\b|\b(?:ir|heat) (?:signatures?|emissions?)\b|\bir\b(?=\s*$)")),
       ('em',re.compile(r"\belectro-?\s?magnetic\b|\bem (?:signatures?|emissions?)\b|\bem\b(?=\s*$)")),
       ('cs',re.compile(r"\bcross[- ]?sections?\b|\bcs signatures?\b")))
TOPIC=re.compile(r"\b(?:signatures?|emissions?)\b")
QUESTION=re.compile(r"^(?:what|what's|whats|how|how's|why|is|are|am|do|does|can|which|should|will|explain|tell|teach|help|lower|reduce|drop|cut)\b")
HIDE=re.compile(r"\bstealthy\b|\bhide (?:my ship )?from (?:(?:the|their|enemy|other) )*(?:radar|scanners?|ships|enem(?:y|ies)|players|pirates|them)\b|\b(?:stay|be|keep|remain) (?:hidden|undetected|unseen|off (?:the |their )?radar)\b|\b(?:avoid|escape) (?:detection|being (?:seen|detected|spotted))\b"
                r"|\bundetect(?:ed|able)\b|\b(?:easy|easier|hard|harder|difficult) to (?:detect|spot|see|find)\b|\bgiv(?:es|ing) (?:me|us) away\b"
                r"|\b(?:sneak|slip) (?:past|by|up)\b|\bshow(?:ing)? up on (?:their |enemy )?(?:radar|scanners?)\b"
                r"|\b(?:how|tips?|advice|explain|teach|help)\b.{0,30}\bstealth\b|\bstealth (?:tips?|advice|work)\b")
# Nexus's own "signature" voice, rock and salvage scan signatures, gear on foot and shopping questions belong elsewhere.
OTHER=re.compile(r"\b(?:voices?|accents?|mining|mineral|minerals|mine|rocks?|ores?|asteroids?|deposits?|salvag\w*|quantanium|scan signatures?|rs|undersuit|armou?r|suit|helmet|on foot|bunkers?|guards?"
                 r"|best|buy|price|cost|vs|versus|compare|mission|contract|cargo|contraband|smuggl\w*|signature (?:edition|series))\b")
MINE=re.compile(r"\b(?:my|this|our) (?:current )?(?:ship|vehicle|fighter)\b|\b(?:am|are) (?:i|we)\b")


def parse(text):
    """{'channel': ir|em|cs|None, 'explain': bool, 'mine': bool, 'text': question} for a stealth question, else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160 or text.strip().startswith('/'):return None
    t=re.sub(r'\s+',' ',text.casefold().replace('\u2019',"'").strip()).rstrip('?.! ')
    t=re.sub(r'^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you |show me )*','',t,count=1)
    from .scan_ask import parse as rock_scan   # "what is a 9510 signature" is a mining scan, not stealth
    if rock_scan(text) is not None:return None
    if OTHER.search(t) or not QUESTION.match(t) and not re.match(r'stealth (?:tips?|advice)\b',t):return None
    named=[key for key,pattern in WHICH if pattern.search(t)]
    if not named and not TOPIC.search(t) and not HIDE.search(t):return None
    about=re.match(r"(?:what|what's|whats|explain|tell|teach)\b",t) and not re.search(r"\b(?:lower|reduce|my|hide|drop|cut)\b",t)
    return {'channel':named[0] if len(named)==1 else None,'explain':bool(about and (named or TOPIC.search(t))),'mine':bool(MINE.search(t)),'text':text.strip()}


def patch(row):
    return [int(p) for p in re.findall(r'\d+',str(row.get('version') or ''))[:6]]


def _table(row,key):
    return row[key] if isinstance(row.get(key),dict) else {}


def figures(row):
    """{'ir','em','cs': number or None, 'loudest': (name, share) | None, 'quantum': added EM | None, 'sides': {side: value}, 'cut': {channel: percent}}"""
    sig=_table(row,'signature');cross=_table(row,'cross_section');groups=_table(sig,'em_groups_shields')
    ir,em=number(sig.get('ir_shields')),number(sig.get('em_shields'))
    parts={k:number(v) for k,v in groups.items()};loudest=None
    # A share is only meaningful when the parts account for the whole.
    if em and parts and None not in parts.values() and abs(sum(parts.values())-em)<=max(3,em*.01):
        key=max(parts,key=parts.get)
        if key in GROUPS:loudest=(key,round(100*parts[key]/em))
    sides={SIDES[a]:number(cross.get(a)) for a in SIDES};sides=sides if all(sides.values()) else {}
    signal=_table(_table(row,'armor'),'signal_multiplier');cut={}
    for key,name in (('ir','infrared'),('em','electromagnetic'),('cs','cross_section')):
        value=number(signal.get(name))
        if value is None:value=number(_table(row,'armor').get('signal_'+name))      # records loaded from a stats file say it this way
        if value is not None and value<1:cut[key]=round(100*(1-value))
    return {'ir':ir or None,'em':em or None,'cs':max(sides.values()) if sides else None,'loudest':loudest,
            'quantum':number(_table(sig,'em_groups_quantum').get('QuantumDrive')) or None,'sides':sides,'cut':cut}


def standing(row,rows):
    """{channel: (ships of its size and game version that are louder, how many were compared)}; needs at least 5 to compare."""
    peers=[figures(r) for r in rows if r.get('is_spaceship') is True and r.get('size_class')==row.get('size_class') is not None
           and r.get('version')==row.get('version') and r['name'].casefold()!=row['name'].casefold()]
    mine=figures(row);found={}
    for key in CHANNELS:
        values=[p[key] for p in peers if p[key]]
        if mine[key] and len(values)>=5:found[key]=(sum(v>mine[key] for v in values),len(values))
    return found


def hull(cut):
    if not cut:return ''
    if len(cut)==3 and len(set(cut.values()))==1:return f'its stealth hull cuts all three signatures by {cut["ir"]}%'
    return 'its hull cuts '+' and '.join(f'{NAMES[k]} by {v}%' for k,v in cut.items())


def angle(sides):
    if not sides:return "Show them the thinnest side of your ship"
    low,high=min(sides,key=sides.get),max(sides,key=sides.get)
    return f'Going by my records, keep your {low} toward them and avoid showing your {high}'


def live(values):
    """What telemetry says is switched on and could go off. Only states actually reported as on."""
    on=[label for key,label in SWITCHES if (values or {}).get(key) is True]
    if not on:return ''
    listed=on[0] if len(on)==1 else ', '.join(on[:-1])+' and '+on[-1]
    return f'Right now your {listed} '+('is' if on==['radar'] else 'are')+' powered.'


def explain(channel):
    if channel:return MEANING[channel]+' '+ACTION[channel]
    return ('Signatures are the three ways other ships notice you: heat, electrical noise and size.\n'+'\n'.join('- '+MEANING[k] for k in CHANNELS)
            +'\nThe lower the numbers, the closer you can get before you are noticed. Ask "how do I stay hidden?" for what to do.')


def reply(kb,ask,values=None,*,spoken=False):
    from .ship_aliases import mentions
    values=values or {}
    with kb.connect() as db:named=mentions(db,ask['text'])
    if len(named)>1:return 'Name one ship at a time: '+' or '.join(named[:4])+'?'
    rows=list(ships(kb));flown=by_class(kb,values.get('ship_class'))
    row=max((r for r in rows if r['name'].casefold()==named[0].casefold()),key=patch,default=None) if named else flown
    if ask['explain'] and not named:
        if spoken and not ask['channel']:return 'Signatures are how other ships notice you. Infrared is your heat, electromagnetic is the noise from powered systems, and cross-section is how big you look from their side. Lower is harder to spot.'
        return explain(ask['channel'])
    # Live switches describe the ship being flown, so they are left out when another ship was asked about.
    now=live(values) if not named or (row and flown and row['name'].casefold()==flown['name'].casefold()) else ''
    data=figures(row) if row else None
    if data is None or not any(data[k] for k in CHANNELS):
        if named:return f'My record for the {named[0]} has no signature numbers.'
        return general(ask['channel'],now,spoken)
    return (say if spoken else write)(row,data,ask['channel'],now,standing(row,rows))


def general(channel,now,spoken):
    if channel:text=explain(channel)
    else:text="Power down what you don't need, weapons first. Stay out of quantum, and keep the thinnest side of your ship toward them."
    tail=' Bring shields and weapons back the moment you are spotted.'
    text+=tail+(' '+now if now else '')
    return text if spoken else text+'\nName your ship, or sit in it with telemetry connected, and I can say what gives it away.'


def verdict(places):
    """Plain word for where the ship stands among ships its size, from the average share it is quieter than."""
    if not places:return ''
    share=sum(a/b for a,b in places.values())/len(places)
    return 'quiet' if share>=.65 else 'about average' if share>=.35 else 'loud'


def say(row,data,channel,now,places):
    if channel:
        value=data[channel];text=(f"The {row['name']} is recorded at {value:,.0f} {NAMES[channel]}"+(' from its worst angle' if channel=='cs' else '')+'. ' if value else '')
        return (text+(angle(data['sides'])+'.' if channel=='cs' else ACTION[channel])+(' '+now if now and channel=='em' else '')).strip()
    word=verdict(places);cut=hull(data['cut'])
    text=f"The {row['name']} is {word} for its size"+(f': {cut}' if cut else '')+'. ' if word else (f"On the {row['name']}, {cut}. " if cut else '')
    if data['loudest']:text+=f"{GROUPS[data['loudest'][0]].capitalize()} make the most noise, so switch off what you don't need, weapons first. "
    else:text+="Switch off what you don't need, weapons first. "
    text+=angle(data['sides'])+'. Bring shields and weapons back the moment you are spotted.'
    return text+(' '+now if now else '')


def write(row,data,channel,now,places):
    word=verdict(places);cut=hull(data['cut']);lines=[]
    lines.append(f"The {row['name']}"+(f' is {word} for its size' if word else "'s signatures")+(f': {cut}' if cut else '')+'.')
    for key in (channel,) if channel else CHANNELS:
        if not data[key]:lines.append(f'- {NAMES[key].capitalize()}: not in my records. {MEANING[key]}');continue
        line=f'- {NAMES[key].capitalize()} {data[key]:,.0f}'
        if key=='cs':line+=' at its largest ('+', '.join(f'{side} {value:,.0f}' for side,value in sorted(data['sides'].items(),key=lambda s:s[1]))+')'
        if key in places:line+=f', lower than {places[key][0]} of {places[key][1]} other ships its size'
        line+=f'. {MEANING[key]}'
        if key=='em' and data['loudest']:line+=f" Here {GROUPS[data['loudest'][0]]} make {data['loudest'][1]}% of it."
        lines.append(line)
    lines.append('What to do:')
    if channel in (None,'em'):
        lines.append("- Switch off what you don't need, weapons first, then shields if nobody is near. Less power drawn means less noise from the power plants.")
        if data['quantum']:lines.append(f"- Stay out of quantum near them: the quantum drive adds about {data['quantum']:,.0f} electromagnetic.")
    if channel in (None,'ir'):lines.append('- '+ACTION['ir'].replace('To lower it, run','Run',1))
    if channel in (None,'cs'):lines.append('- '+angle(data['sides'])+'. Rocks and moons between you also help.')
    lines.append('- Bring shields and weapons back the moment you are spotted. Being quiet does not stop shots.')
    if now:lines.append(now)
    lines.append(f"Numbers are from the Wiki ship record (game version {row.get('version') or 'unknown'}): factory loadout with everything powered. Your HUD shows the real ones. "
                 "I can't see your live signatures or say at what distance you'd be noticed, and which side is which in the cross-section numbers is my reading of the record.")
    return '\n'.join(lines)
