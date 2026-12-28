"""Names speech recognition got wrong: "where can I refuel near crew sader" means Crusader.

Compares how words sound with the ship, place and trade good names Nexus knows. Only the words in a name's place are looked at
("near ...", "fight a ...", "how much is a ..."), only when they are not a known name already, and only one clear match is used.
The player sees what it was taken for. Pure and local: no model, nothing saved.
"""
import difflib
import re

from .name_slot import repaired as name_slot
from .reword import reworded

# Names worth hearing wrong: the records also hold hundreds of asteroids and outposts, which would match by chance.
PLACES=frozenset(('Planet','Moon','LandingZone','Star','SolarSystem','Manmade','Manmade_VisibleOnInteraction','JumpPoint'))
NEAR=re.compile(r"\b(?:near(?:est)?(?: to)?|around|in|at|by|from|to|close to|over)\s+",re.I)
SHIP=re.compile(r"\b(?:fight|beat|kill|escape|outrun|versus|vs|against|claim on|compare|buy|cost of|how (?:much|fast|big) (?:is|does|are)|flying|much cargo does)\s+(?:(?:an?|the|my|from)\s+)*",re.I)
GOODS=re.compile(r"\b(?:sell|unload|offload|haul|buying|selling)\s+(?:(?:an?|the|my|some)\s+)*",re.I)
END=re.compile(r"[?.!,]|\b(?:and|or|vs|versus|with|for|near|around|in|at|cost|costs|hold|holds|carry|please|go|have|now)\b",re.I)
# Heard this way often enough, and too short or too different to go by sound alone.
FIXED=((re.compile(r"\b[Hh]ow much is it (?=[A-Z])"),'how much is a '),
       (re.compile(r"\bPyro(I{1,3}|IV|VI?)\b"),r'Pyro \1'),
       (re.compile(r"^canahilux\b",re.I),'can a Helix'),
       (re.compile(r"\b(have|has) of(?=[?.! ]*$)",re.I),r'\1'),
       (re.compile(r"\b(\d{3}) a half(?=[?.! ]*$)",re.I),r'\1a have'),
       (re.compile(r"\b(\d{3})-i-come\b",re.I),r'\1i come'),
       (re.compile(r"\b([a-z])-have\b",re.I),r'\1 have'),
       (re.compile(r"\bmishave\b",re.I),'MIS have'),
       (re.compile(r"\bexhold\b",re.I),'EX hold'),
       (re.compile(r"\bunhold(?=[?.! ]*$)",re.I),'hold'),
       (re.compile(r"\bhull behold\b",re.I),'Hull B hold'),
       (re.compile(r"\bhull become with\b",re.I),'Hull B come with'),
       (re.compile(r"\bpallet income with\b",re.I),'Paladin come with'),
       (re.compile(r"\b((?:refuel|repair my ship|repair|repairs|hospital|clinic|fuel)) nears (?:ever|effort)\b",re.I),r'\1 near Zephyr'),
       (re.compile(r"\bclinic toervasos\b",re.I),'clinic to HDRSO-Stott'),
       (re.compile(r"(?:\s*//+)+\s*$"),''),                      # Whisper sometimes ends a sentence with slashes
       (re.compile(r"\bhitch rate\b|^hit rate(?= of\b)",re.I),'pitch rate'),
       (re.compile(r"\b(near|to)-(?=[a-z])",re.I),r'\1 '),
       (re.compile(r"\b(\d+) (?!scu\b)(?:seu|su|skews?|s\.? ?c\.? ?u\.?s?|s see you|issue)\b",re.I),r'\1 scu'),
       (re.compile(r"\b(my|the) whole(?=[?.! ]*$)",re.I),r'\1 hull'),
       (re.compile(r"\bquantum (?:feel|fool|full|few)\b",re.I),'quantum fuel'),
       (re.compile(r"\bcrime (?:stab|stats?|start|that)\b",re.I),'crimestat'),
       (re.compile(r"\b(in|to|near|around) (?:pie ?row|pie ?ro|pirow|tyro|pyre o)\b",re.I),r'\1 Pyro'),
       (re.compile(r"\b(in|to|near|around) (?:stand ?in|stan ton|standton|staten)\b",re.I),r'\1 Stanton'),
       (re.compile(r"\b(?!auec\b)(?:a ?you ?easy|a ?u ?e ?c|alpha you see)\b",re.I),'aUEC'),
       # Heard on the player's PC in the long voice check of 2026-12-24.
       (re.compile(r"\bgladiest\b",re.I),'Gladius'),(re.compile(r"\bcutless\b",re.I),'Cutlass'),(re.compile(r"\b(?:carock|karak)\b",re.I),'Carrack'),
       (re.compile(r"\benvil\b",re.I),'Anvil'),(re.compile(r"\bAC2\b",re.I),'a C2'),(re.compile(r"\bAP4[- ]?AR\b",re.I),'a P4-AR'),
       (re.compile(r"\bquantinium\b",re.I),'Quantainium'),(re.compile(r"\bhaddonite\b",re.I),'Hadanite'),
       (re.compile(r"\bwhere can i mind\b",re.I),'where can I mine'),(re.compile(r"\bbest rival\b",re.I),'best rifle'),
       (re.compile(r"\bsize (?:to|too),? (?=(?:quantum|shield|power|cooler))",re.I),'size 2 '),
       (re.compile(r"\btear (?:to|two|2) (?=med ?beds?\b)",re.I),'tier 2 '),(re.compile(r"\bmad ?bed\b",re.I),'med bed'),
       (re.compile(r"\bmy response point\b",re.I),'my respawn point'),(re.compile(r"\bwhen his (?=sun(?:set|rise)\b)",re.I),'when is '),
       (re.compile(r"\bsell my door\b",re.I),'sell my ore'),(re.compile(r'\b(iron|quartz|stims)worth\b',re.I),r'\1 worth'),(re.compile(r"^mi (?=(?:thirsty|hungry|hurt|bleeding)\b)",re.I),'am I '),
       # Heard on the player's PC in the overnight voice check of 2026-12-27.
       (re.compile(r"\bhow many (?:seu|su)\b",re.I),'how many SCU'),(re.compile(r"\bwhole health\b",re.I),'hull health'),
       (re.compile(r"\bwhat (?:wars|oars)(?= (?:are on|can you mine)\b)",re.I),'what ores'),
       (re.compile(r"\bgood 4(?=[?.! ]*$)",re.I),'good for'),(re.compile(r"\b(how much (?:does|do) .{2,40}?) cell for\b",re.I),r'\1 sell for'),
       (re.compile(r"\bhow much (?:hole|hold|whole)(?= does .{1,40} have\b)",re.I),'how much hull'),
       (re.compile(r"\bis a (?=day or night\b)",re.I),'is it '),(re.compile(r"^is a (?=(?:the )?(?:landing gear|gear)\b)",re.I),'is the '),
       (re.compile(r"\b(priciest|quickest|fastest|cheapest|biggest|first) chip\b",re.I),r'\1 ship'),
       (re.compile(r"\bwhich chips?(?= (?:can i get for|should a new player|is best for bount)\b)",re.I),'which ship'),
       (re.compile(r"\bmedbeds\b",re.I),'med beds'),(re.compile(r"\bmedevac\b",re.I),'Medivac'),
       (re.compile(r"\bas(?= the quantum drive spooled\b)",re.I),'has'),(re.compile(r"\bquantum fuel app(?=[?.! ]*$)",re.I),'quantum fuel at'),
       (re.compile(r"\bhow much here(?= do i have\b)",re.I),'how much air'),(re.compile(r"\borcs(?= can one player\b)",re.I),'orgs'),
       (re.compile(r"\b(orbit) are (?:at )?corp\b",re.I),r'\1 ArcCorp'),(re.compile(r"\bto our corp\b",re.I),'to ArcCorp'),
       (re.compile(r"\bwhen his son rise\b",re.I),'when is sunrise'),(re.compile(r"\bson rise\b",re.I),'sunrise'),(re.compile(r"\b(time is it at) (?:orazin|orzen)\b",re.I),r'\1 Orison'),
       (re.compile(r"\bhaddnights\b",re.I),'Hadanite'),(re.compile(r"\bdumpers depot\b",re.I),"Dumper's Depot"),
       (re.compile(r"\b(?:hulsey|halsey)(?= set me back\b)",re.I),'Hull C'),(re.compile(r"\ba holly(?= carry\b)",re.I),'a Hull A'),
       (re.compile(r"\bhull acost\b",re.I),'Hull A cost'),(re.compile(r"\bE-S-U's\b",re.I),'ES use'),
       (re.compile(r"\bfreelancer misuse\b",re.I),'Freelancer MIS use'),(re.compile(r"\bAurora Mr\. hold\b",re.I),'Aurora MR hold'),
       (re.compile(r"^ken and(?= arbor break\b)",re.I),'can an'),
       (re.compile(r"\bmind on\b",re.I),'mine on'),(re.compile(r"\bis (?:a dark at|it dark (?:a|and))\b",re.I),'is it dark at'),
       (re.compile(r"\brefueled to\b",re.I),'refuel to'),(re.compile(r"(\bhow much can .{1,60}?) is carried\b",re.I),r'\1 carry'),
       (re.compile(r"\b(?:crutas|croutas)\b",re.I),'crew does'),(re.compile(r"\bF7C M\b",re.I),'F7C-M'),
       (re.compile(r"(\bhow much hull does .{1,40}?) half(?=[?.! ]*$)",re.I),r'\1 have'),(re.compile(r"\baccost\b",re.I),'cost'),(re.compile(r"\bGoode? for(?=[?.! ]*$)"),'good for'),
       (re.compile(r"\b(?:become|outcome|succumb) with(?=[?.! ]*$)",re.I),'come with'),
       (re.compile(r"\b(freelancer) mis-?(?=(?:cost|carry|need|come|hold)\b)",re.I),r'\1 MIS '),
       (re.compile(r"\bi-?hold(?=[?.! ]*$)",re.I),'hold'),(re.compile(r"\bq-hold(?=[?.! ]*$)",re.I),'Q hold'),(re.compile(r"\bx-hold(?=[?.! ]*$)",re.I),'EX hold'),
       (re.compile(r"(\bwhich shield does .{1,40}?) used(?=[?.! ]*$)",re.I),r'\1 use'),
       (re.compile(r"(\bwhich shield does (?:the )?315) ?pus(?=[?.! ]*$)",re.I),r'\1p use'),
       (re.compile(r"(\bwhich shield does (?:the )?135) ?cu'?s(?=[?.! ]*$)",re.I),r'\1c use'),
       (re.compile(r"(\bwhich shield does .{1,40}?) (SM|DS)U'?s(?=[?.! ]*$)",re.I),r'\1 \2 use'),
       (re.compile(r"(\bwhich shield does .{1,40}?) muse(?=[?.! ]*$)",re.I),r'\1 use'),
       (re.compile(r"\bwhere do i get them off\b",re.I),'where do I get the MOTH'),(re.compile(r"\bwho sells them all\b",re.I),'who sells the MOLE'),
       (re.compile(r"^(where can i repair) (?:nier|near) *(?=hix research|deacon's research|viva opa|star lite clinic|point wayne|stags rot)",re.I),r'\1 near '),
       (re.compile(r"^(where can i repair) nira tritus (?=paf|olp)",re.I),r'\1 near Attritus '),
       (re.compile(r"^(how long to claim) of alkiri(?=[?.! ]*$)",re.I),r'\1 a Valkyrie'),
       # Flight axes are easily confused with years and ship roles.
       (re.compile(r"^(what is the )(?:year 8|u[- ]8|your rate|u-rate)(?= of the )",re.I),r'\1yaw rate'),
       (re.compile(r"^(what is the )role rate(?= of the )",re.I),r'\1roll rate'),
       # Orders: only the whole sentence.
       (re.compile(r"^speaks lower(?=[.!]?$)",re.I),'speak slower'),
       (re.compile(r"^((?:nexus[, ]+)?)deploy chef(?=[.!]?$)",re.I),r'\1deploy chaff'),
       (re.compile(r"^((?:nexus[, ]+)?deploy) players(?=[.!]?$)",re.I),r'\1 flares'),
       (re.compile(r"^((?:nexus[, ]+)?)divers(?= power to (?:weapons|engines|shields)[.!]?$)",re.I),r'\1divert'),
       (re.compile(r"^((?:nexus[, ]+)?reset my) pimps(?=[.!]?$)",re.I),r'\1 pips'),
       (re.compile(r"^((?:nexus[, ]+)?)scanderping(?=[.!]?$)",re.I),r'\1scanner ping'),
       (re.compile(r"^((?:nexus[, ]+)?)ray shields(?=[.!]?$)",re.I),r'\1raise shields'),
       (re.compile(r"^((?:nexus[, ]+)?launch) players(?=[.!]?$)",re.I),r'\1 flares'),(re.compile(r"^((?:nexus[, ]+)?launch) chief(?=[.!]?$)",re.I),r'\1 chaff'))
ORDINARY=frozenset('''armor armour ammo weapon weapons guns rifle rifles pistol pistols helmet helmets clothes clothing food drinks water medicine medpen medpens supplies ship ships fighter
fighters shield shields cooler coolers missile missiles paint paints pirate pirates player players cargo stuff things some more another other here there home work night today
tonight tomorrow town city store shop station money cash credits something anything someone people house party power engine engines radar scanner space planet moon enemy enemies
dinner lunch time times first last next long cost costs'''.split())
SOUNDS=((r'ph','f'),(r'gh(?=[td]|$)',''),(r'wr','r'),(r'sch|sh','S'),(r'ch','k'),(r'ck|q','k'),(r'c(?=[iey])','s'),(r'c','k'),(r'x','ks'),(r'z','s'),(r'nd','n'),(r'dg','j'))


def letters(text):return re.sub(r'[^a-z0-9]','',str(text).casefold())


def sound(text):
    """The consonants a listener would hear, for example "krsdr" for both Crusader and "crew sader"."""
    s=letters(re.sub(r'\bkn','n',str(text),flags=re.I))
    for pattern,to in SOUNDS:s=re.sub(pattern,to,s)
    return re.sub(r'(.)\1+',r'\1',re.sub(r'[aeiouhwy]','',s))


def names(kb):
    """{'place'|'ship'|'good': {letters: name}} from the saved records."""
    from .fight_ask import NICKNAMES
    from .item_value import COMMODITIES
    from .refuel_ask import locations,system_name
    from .ship_facts import FILLER
    from .ready_records import entries
    out={'place':{},'ship':{},'good':{letters(n):n.title() for n in COMMODITIES}}
    for row in locations(kb):
        kind=row.get('type');kind=kind.get('name') if isinstance(kind,dict) else None
        if kind in PLACES and len(letters(row['name']))>=4:out['place'].setdefault(letters(row['name']),row['name'])
        if system_name(row):out['place'].setdefault(letters(system_name(row)),system_name(row))
    # Use the same current records at startup and after the in-memory shelf has loaded.
    ships=set();tractors=set()
    with kb.connect() as db:
        for _,name,_,row in entries(db,'ships'):
            if not isinstance(name,str) or not 0<len(name)<=200:continue
            ships.add(name)
            if row.get('class_name')=='ARGO_MPUV_1T':tractors.add(name)
    for name in sorted(ships):
        short=re.sub(r'^(?:MISC|Argo) ','',name);out['ship'].setdefault(letters(short),short)
        plain=re.sub(r'\s+Mk [IVX]+\b','',short);out['ship'].setdefault(letters(plain),plain)      # nobody says the mark
        for word in re.findall(r"[A-Za-z][A-Za-z'\-]{3,}",short):
            if word.casefold() not in FILLER:out['ship'].setdefault(letters(word),word)
    for word in NICKNAMES:out['ship'].setdefault(letters(word),word)
    # The ARGO_MPUV_1T lost "Tractor" in the Wiki. Only use the short form for that same hull.
    out.update(every(kb,out))
    if tractors=={'MPUV'} and 'mpuvtractor' not in out['all ship']:
        out['ship']['mpuvtractor']=out['all ship']['mpuvtractor']='MPUV'
    return out


def every(kb,out):
    """All names of a kind, for questions whose shape says a name of that kind comes next (name_slot.py)."""
    from . import ready_records
    from .name_slot import key
    from .refuel_ask import locations
    spots={key(n):n for n in out['place'].values()};guns={};words=set()
    for row in locations(kb):
        kind=row.get('type');kind=kind.get('name') if isinstance(kind,dict) else None
        if kind in PLACES or kind=='Outpost':spots.setdefault(key(row['name']),row['name'])
    with kb.connect() as db:
        for row in ready_records.rows(db,'items_WeaponPersonal'):
            name=row.get('name')
            if isinstance(name,str) and len(name)<=60 and '"' not in name:guns.setdefault(key(name),name)
        for name, in db.execute("SELECT DISTINCT name FROM records WHERE category GLOB 'items_*' LIMIT 40000"):
            if isinstance(name,str):words.update(re.findall(r'[a-z]+',name.casefold()))
    ships={key(n):n for n in out['ship'].values()}
    return {'all place':spots,'all ship':ships,'all gun':guns,'all good':{key(n):n for n in out['good'].values()},'words':words}


def match(words,known):
    """The one known name these words sound like, or None."""
    said=letters(words)
    if len(said)<4 or said in known or said in ORDINARY:return known.get(said)
    heard=sound(words);found=[]
    for key,name in known.items():
        if abs(len(key)-len(said))>4:continue
        alike=difflib.SequenceMatcher(None,said,key).ratio();same=len(heard)>=3 and heard==sound(key)
        if same and alike>=(.6 if " " in words.strip() else .75) or alike>=.84 and said[0]==key[0]:found.append((alike+.2*same,name))
    found.sort(key=lambda f:-f[0])
    return found[0][1] if found and (len(found)==1 or found[0][0]-found[1][0]>.05) else None


def span(text,start,known):
    """(end, name) for the words right after a cue, longest first; None when they are a known name or like none."""
    stop=END.search(text,start);rest=text[start:stop.start() if stop else len(text)]
    # "buck and ear" holds a joining word, so also look past the first one.
    wide=re.split(r'[?.!,]',text[start:],maxsplit=1)[0]
    for part in dict.fromkeys((rest,wide)):
        words=list(re.finditer(r"[\w'-]+",part))[:4]
        for n in range(len(words),0,-1):
            said=part[:words[n-1].end()];exact=known.get(letters(said));name=exact or match(said,known)
            if name is None:continue
            # "constellation tourist" is more than a Constellation, but "Gladius over" is not: the last word must be part of the name.
            if not exact and any(letters(part[:words[i-1].end()]) in known for i in range(1,n)) and sound(said)!=sound(name) and \
               difflib.SequenceMatcher(None,letters(words[n-1][0]),letters(name.split()[-1])).ratio()<.55:continue
            return start+words[n-1].end(),name
    return None


def repaired(text,known):
    """The sentence with misheard names put right, or the text itself."""
    if not isinstance(text,str) or not 4<=len(text)<=240 or text.lstrip().startswith('/'):return text
    for pattern,to in FIXED:text=pattern.sub(to,text)
    text=reworded(text)                                  # other words for a question Nexus knows
    text=name_slot(text,known,sound,ORDINARY)     # a question of a known shape first: it can try every saved name
    for cue,kind in ((NEAR,'place'),(SHIP,'ship'),(GOODS,'good')):
        for found in reversed(list(cue.finditer(text))):
            hit=span(text,found.end(),known[kind])
            if hit is None:continue
            said=text[found.end():hit[0]]
            if said.casefold()!=hit[1].casefold():text=text[:found.end()]+hit[1]+text[hit[0]:]
    return text
