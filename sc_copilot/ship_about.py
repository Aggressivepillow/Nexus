"""Everyday questions about a named ship: crew, size, guns, fitted parts, beds and role.

"how many people can crew the Constellation", "what guns does the Arrow have", "does the Cutlass Red have a med bed".
Read straight from the saved record, newest first, so the local model never has to guess. No model, no network. A
question that names no saved ship is left to the other advisors.
"""
import re
from collections import Counter

from .ship_aliases import EDITION
from . import ready_records
from .ship_catalog import number
from .stat_ask import clean, patch, ship, squash, tokens, version_note

_X=r"(?:the |a |an )?(?P<x>[\w'][\w' .-]{0,50}?)"
_PART=r"(?P<part>shields?(?: generators?)?|quantum drive|power plants?|coolers?|radar|components|parts)"
FORMS=tuple((kind,re.compile(pattern)) for kind,pattern in (
    ('crew',r"how many (?:people|players|crew(?: members)?|seats) (?:can |does |do )?(?:crew|fit (?:in|on)|go (?:in|on)|fly) "+_X),
    ('crew',r"how many (?:people|players|crew(?: members)?|seats) (?:does|do|can) "+_X+r" (?:have|need|take|hold|carry|seat)"),
    ('crew',r"how big (?:a )?crew (?:does|do) "+_X+r" need"),
    ('crew',r"how many (?:people|players|crew(?: members)?) does it take to (?:fly|crew|run) "+_X),
    ('crew',r"what is the crew (?:size|count) (?:of|on|for) "+_X),
    ('solo',r"can (?:one person|a single person|i) (?:fly|run|crew|use) "+_X+r"(?: (?:alone|solo|by myself|on my own))?"),
    ('solo',r"is "+_X+r" (?:a )?(?:solo|single[- ]seat(?:er)?)(?: ship| friendly)?"),
    ('size',r"how (?:big|long|wide|tall|large) is "+_X),
    ('size',r"what (?:size|dimensions) is "+_X),
    ('size',r"(?:what (?:is|are) )?(?:the )?(?:size|length|dimensions) of "+_X),
    ('guns',r"what (?:weapons|guns|armament) (?:does|do|is on|are on) "+_X+r"(?: (?:have|carry|come with))?"),
    ('parts',r"(?:what|which) "+_PART+r" (?:is|are) (?:on|in) "+_X),
    ('parts',r"(?:what|which) "+_PART+r" (?:does|do) "+_X+r" (?:have|use|come with|run)"),
    ('parts',r"what is the "+_PART+r" (?:on|in|of) "+_X),
    ('guns',r"how many (?:guns|weapons) (?:does|do) "+_X+r" (?:have|carry|mount)"),
    ('bed',r"(?:does|do) "+_X+r" have (?:a |any )?(?P<med>med(?:ical)? ?)?beds?"),
    ('bed',r"(?:is there|are there) (?:a |any )?(?P<med>med(?:ical)? ?)?beds? (?:on|in) "+_X),
    ('role',r"what is "+_X+r" (?:(?:used|good) )?for"),
    ('rate',r"what is the rate of "+_X),
    ('role',r"what is the role of "+_X),
    ('role',r"what (?:role|kind of ship|type of ship) is "+_X),
))
PART_TYPES={'shield':('Shield',),'quantum drive':('QuantumDrive',),'power plant':('PowerPlant',),'cooler':('Cooler',),'radar':('Radar',)}
LABELS={'Shield':'shield generator','QuantumDrive':'quantum drive','PowerPlant':'power plant','Cooler':'cooler','Radar':'radar'}


def parse(question):
    """(kind, ship words, match) or None. Pure."""
    if not isinstance(question,str) or len(question)>200:return None
    text=clean(question)
    if text.startswith('/'):return None
    for kind,form in FORMS:
        if m:=form.fullmatch(text):return kind,m['x'].strip(),m
    return None


def find(db,said):
    """(newest-first records of one ship, []) or ([], names to choose from) or ([], [])."""
    rows=list(ready_records.rows(db,'ships'));found=ship(db,said)
    names=found if isinstance(found,list) else [found['name']] if found else []
    if not names:      # "Constellation Andromeda" for the "Constellation Mk IV Andromeda", or a whole family by one word
        words=set(tokens(said))
        if not words or squash(said) in ('ship','myship','it','this'):return [],[]
        names=sorted({r['name'] for r in rows if isinstance(r.get('name'),str) and words<=set(tokens(r['name']))},key=len)
        if len(words)==1:
            opens=[n for n in names if tokens(n)[0] in words]   # a family name opens the name; "a jump" is not the 890 Jump
            if opens and all(EDITION.search(n) for n in opens):opens=[n for n in names if not EDITION.search(n)]   # "Hornet" is not only its paint
            names=opens
        # an edition or paint only adds words to another name: leave it out of the choice
        names=[n for n in names if not any(set(tokens(o))<set(tokens(n)) for o in names)]
    if len(names)!=1:return [],names
    mine=[r for r in rows if r.get('name')==names[0]]
    return sorted(mine,key=lambda r:patch(r.get('version')),reverse=True),[]


def having(rows,key):
    """The newest record that states this, since a loaded stats file holds less than the Wiki's."""
    return next((r for r in rows if r.get(key)),None)


def counted(names):
    return ', '.join(f'{n}x {name}' if n>1 else name for name,n in Counter(names).items())


def crew_line(name,row,solo):
    crew=row.get('crew') or {};low,high=number(crew.get('min')),number(crew.get('max'))
    if not low and not high:return None
    low=int(low or high);high=int(high or low)
    stations=number((row.get('seating') or {}).get('crew_stations'))
    if high<low:return f'{name}: my record gives a crew of {low}'+(f', with {int(stations)} crew stations' if stations else '')+version_note(row)+'.'
    span=f'a crew of {low}' if low==high else f'{low} to {high} crew'
    if not solo:return f'The {name} takes {span}{version_note(row)}.'
    if low<=1:return f'Yes, the {name} can be flown by one person. My record lists {span}{version_note(row)}.'
    return f'The {name} is not meant to be run alone: my record lists {span}{version_note(row)}.'


def guns_line(name,row):
    weaponry=row.get('weaponry') or {};turrets=row.get('turrets') if isinstance(row.get('turrets'),dict) else {}
    fixed=[w['name'] for w in ((weaponry.get('fixed_weapons') or {}).get('weapons') or []) if isinstance(w,dict) and isinstance(w.get('name'),str)]
    out=[]
    if fixed:out.append('pilot guns: '+counted(fixed))
    for key,label in (('manned','crewed'),('remote','remote')):
        n=len(turrets.get(key) or [])
        if n:out.append(f'{n} {label} turret'+('s' if n>1 else ''))
    missiles=number((weaponry.get('missiles') or {}).get('count'))
    if missiles:out.append(f'{int(missiles)} missiles')
    return f'{name}: '+'; '.join(out)+version_note(row)+'.' if out else None


def parts_line(name,row,part):
    key=next((k for k in PART_TYPES if part.startswith(k)),None)
    types=PART_TYPES[key] if key else tuple(LABELS)
    fitted={t:[] for t in types}
    for port in row.get('ports') or []:
        if not isinstance(port,dict) or port.get('type') not in fitted:continue
        item=port.get('equipped_item')
        if isinstance(item,dict) and isinstance(item.get('name'),str):fitted[port['type']].append(item['name'])
    out=[f'{LABELS[t]}: {counted(v)}' for t,v in fitted.items() if v]
    return f'The {name} comes with '+'; '.join(out)+version_note(row)+'.' if out else None


def bed_line(name,row,medical):
    seating=row.get('seating') or {}
    if 'beds' not in seating:return None
    beds=int(number(seating.get('beds')) or 0)
    med=[f'{int(n)} tier {str(t).lstrip("T")} medical bed'+('s' if n>1 else '') for t,n in (seating.get('medical_beds') or {}).items() if number(n)]
    if medical:
        return (f'Yes, the {name} has '+' and '.join(med) if med else f'My records show no medical bed on the {name}')+version_note(row)+'.'
    if not beds and not med:return f'My records show no bed on the {name}{version_note(row)}.'
    said=f'{beds} bed'+('s' if beds!=1 else '') if beds else ' and '.join(med)
    extra=f', including {" and ".join(med)}' if med and beds else ''
    return f'Yes, the {name} has {said}{extra}{version_note(row)}.'


def reply(kb,question):
    """The answer from the saved ship record, or None when this isn't such a question."""
    asked=parse(question)
    if asked is None:return None
    kind,said,m=asked
    with kb.connect() as db:
        rows,choices=find(db,said)
    if choices:return 'Which one: '+', '.join(choices[:8])+'?'
    if not rows:return None
    name=str(rows[0].get('name'))[:100]
    if kind=='rate':return f"Which rate for the {name} do you mean? Pitch, yaw or roll?"
    key={'crew':'crew','solo':'crew','size':'sizes','guns':'weaponry','parts':'ports','bed':'seating','role':'role'}[kind]
    row=having(rows,key)
    if kind=='guns':return (row is not None and guns_line(name,row)) or f'My records list no guns on the {name}.'
    if kind=='parts':      # a ground vehicle has no quantum drive: say so rather than leave it to the model to invent one
        what=m['part'].rstrip('s') if m['part']!='components' and m['part']!='parts' else 'component'
        return (row is not None and parts_line(name,row,m['part'])) or f'My records list no {what} on the {name}.'
    if row is None:return f'My records list no size for the {name}.' if kind=='size' else None
    if kind in ('crew','solo'):return crew_line(name,row,kind=='solo')
    if kind=='size':
        sizes=row.get('sizes') or {}
        shown=[f'{number(sizes[k]):g} m {label}' for k,label in (('length','long'),('beam','wide'),('height','tall')) if number(sizes.get(k))]
        return f'The {name} is '+', '.join(shown)+version_note(row)+'.' if shown else f'My records list no size for the {name}.'
    if kind=='bed':return bed_line(name,row,bool(m['med']))
    career=row.get('career')
    return f'The {name} is listed as {row["role"]}'+(f', in the {career} line of work' if isinstance(career,str) else '')+version_note(row)+'.' if isinstance(row.get('role'),str) else None
