"""The crafting blueprints the player has: noted from the game log as they arrive, or told to Nexus (2026-12-24).

The log only shows a blueprint at the moment it is received, so older ones are unknown until the player says them
("I have the P4-AR blueprint"). Only the blueprint's name and the date are kept, on this PC (DATA/blueprints_owned.json).
"""
import json
import re
import time
from pathlib import Path

from .safe_store import read,write

FORMAT='nexus-blueprints-v1'
MAX=2000
LIMIT=512*1024
# A text pack puts class, size and grade in front of a part's name ("Mil/2/A JS-400"), or a missile's tracking type ("[EM] ").
PACK=re.compile(r'^(?:(?:civ|cmp|ind|mil|sth)/\d{1,2}/[a-z]|\[(?:ir|em|cs)\])\s+',re.I)


def path(data=None):
    if data is None:from .core import DATA as data
    return Path(data)/'blueprints_owned.json'


def tidy(name):
    name=' '.join(str(name).replace('\xa0',' ').split()).strip(' :-."\'')
    name=PACK.sub('',name)
    return name if 2<=len(name)<=100 and name.isprintable() else ''


def key(name):return re.sub(r'[^0-9a-z]','',str(name).casefold())


def load(file=None):
    """[{'name','at'}] in the order they were added. OSError when the file is held by another program."""
    data=read(file or path(),limit=LIMIT)
    rows=data.get('blueprints') if data.get('format')==FORMAT else None
    return [{'name':r['name'],'at':str(r.get('at',''))[:10]} for r in (rows if isinstance(rows,list) else [])[:MAX]
            if isinstance(r,dict) and isinstance(r.get('name'),str) and tidy(r['name'])]


def save(rows,file=None):
    write(file or path(),json.dumps({'format':FORMAT,'blueprints':rows[-MAX:]},indent=1),format=FORMAT,limit=LIMIT)


def add(name,file=None,*,now=None):
    """True when it is new."""
    name=tidy(name)
    if not name:return False
    rows=load(file)
    if any(key(r['name'])==key(name) for r in rows):return False
    save(rows+[{'name':name,'at':time.strftime('%Y-%m-%d',time.localtime(now))}],file);return True


def find(rows,words):
    want=key(words)
    exact=[r for r in rows if key(r['name'])==want]
    return exact or [r for r in rows if len(want)>=3 and want in key(r['name'])]


def clean(text):
    t=' '.join(str(text).replace('\u2019',"'").split()).rstrip(' ?.!')
    return re.sub(r'^(?:(?:nexus|hey|ok|okay|so)[, ]+)+','',t,flags=re.I)


LIST=re.compile(r"(?:(?:what|which) (?:crafting )?blueprints? (?:do|have) i (?:have|got|own)(?: (?:got|so far))?|(?:list|show)(?: me)? my (?:crafting )?blueprints|how many (?:crafting )?blueprints (?:do|have) i (?:have|got|own)(?: got)?|my blueprints)",re.I)
HAS=re.compile(r"(?:do i (?:have|own)|have i (?:got|unlocked)|did i (?:get|unlock)) (?:the |a |an )?(?:blueprint (?:for|of) (?:the |a |an )?(?P<a>.{2,80})|(?P<b>.{2,80}?) blueprint)(?: yet)?",re.I)
ADD=re.compile(r"(?:(?:i (?:already )?(?:have|own|got|unlocked)|add|note|remember)(?: that i have)?) (?:the |a |an )?(?:blueprint (?:for|of) (?:the |a |an )?(?P<a>.{2,80})|(?P<b>.{2,80}?) blueprint)",re.I)
DROP=re.compile(r"(?:forget|remove|delete) (?:the |a |an |my )?(?:blueprint (?:for|of) (?:the )?(?P<a>.{2,80})|(?P<b>.{2,80}?) blueprint)",re.I)
VAGUE={'a','any','this','that','the','my','new','one','crafting'}


def parse(text):
    """('list', ''), ('has', name), ('add', name), ('drop', name) or None. Pure."""
    if not isinstance(text,str) or len(text)>160:return None
    t=clean(text)
    if LIST.fullmatch(t):return 'list',''
    for kind,pattern in (('has',HAS),('add',ADD),('drop',DROP)):
        if m:=pattern.fullmatch(t):
            name=(m['a'] or m['b']).strip()
            return None if name.casefold() in VAGUE else (kind,name)
    return None


def reply(text,file=None,*,change=True):
    """change=False answers questions only and leaves saying and forgetting to a caller that may save."""
    ask=parse(text)
    if ask is None or not change and ask[0] in ('add','drop'):return None
    kind,words=ask
    try:
        if kind=='add':
            name=tidy(words)
            if not name:return 'I could not read that blueprint name.'
            return f'Noted, you have the {name} blueprint.' if add(name,file) else f'I already had the {name} blueprint down.'
        rows=load(file)
        if kind=='drop':
            found=find(rows,words)
            if len(found)!=1:return f"I don't have a {words} blueprint noted." if not found else 'Which one: '+', '.join(r['name'] for r in found[:5])+'?'
            save([r for r in rows if r is not found[0]],file);return f"Removed the {found[0]['name']} blueprint from my list."
    except (OSError,ValueError):return 'I could not open the blueprint list just now. Try again in a moment.'
    if kind=='has':
        found=find(rows,words)
        if found:return 'Yes, you have '+', '.join(r['name'] for r in found[:5])+'.'
        return f'I have no {words} blueprint noted. I only know the ones that arrived while I was reading the game log, and the ones you told me.'
    if not rows:return 'I have no blueprints noted yet. New ones are added from the game log as you receive them, or say "I have the P4-AR blueprint".'
    newest=[r['name'] for r in rows[::-1][:8]]
    return f"You have {len(rows)} blueprint{'s' if len(rows)!=1 else ''} noted. Newest first: {', '.join(newest)}"+('.' if len(rows)<=8 else f', and {len(rows)-8} more.')
