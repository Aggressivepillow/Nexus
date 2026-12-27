"""The second part of the long voice check: the same kinds of question asked about every name in the saved records.

The fixed list (voice_sweep_list.py) is asked first and stays comparable between runs. These fill the rest of the hour,
in a new order each time, so later runs reach names that earlier ones did not.
"""
import random
import re

EDITION=re.compile(r'Wikelo|PYAM|Executive|Exec\b|BIS\b|Color|Orange Line|Special|Edition|IKTI|Command Module')

# The third set of wordings (2026-12-27); the earlier ones are in tests/ and the git history.
SHIP=('how much is the {}','where can I buy the {}','how expensive is the {}','where do they sell the {}','what is the cost of the {}',
      'how much cargo does the {} have','what is the cargo of the {}','how fast is the {}','what is the max speed of the {}',
      'who makes the {}','who manufactures the {}','what is the crew size of the {}','how many seats does the {} have',
      'how big is the {}','what size is the {}','what weapons does the {} have','what are the guns on the {}',
      'what shield does the {} have','what shield generator is on the {}','what is the quantum drive on the {}',
      'what is the role of the {}','what is the SCM speed of the {}','how tough is the {}','what is the health of the {}',
      'how long to claim a {}','what is the insurance time on the {}','what is the yaw rate of the {}','what is the roll rate of the {}',
      'give me the specs on the {}','what is the cargo space on the {}')
PLACE=('where can I refuel near {}','closest fuel to {}','where can I repair near {}','where is the nearest hospital to {}','is there a clinic near {}')
BODY=(*PLACE,'is it night at {}','what time is it at {}')
MOON=('what can I mine on {}','what minerals are on {}')
GOOD=('where can I sell {}','what is {} selling for','how much do they pay for {}')
GUN=('how much is the {}','where can I buy the {}','what is the damage of the {}')


def said_ships(names):
    """The names as a player says them: no maker prefix, mark or special edition."""
    out={}
    for name in sorted(names):
        if EDITION.search(name):continue
        short=re.sub(r'\s+Mk [IVX]+\b','',re.sub(r'^(?:MISC|Argo) ','',name)).strip()
        if short:out.setdefault(short.casefold(),short)
    return tuple(out.values())


def records(kb):
    """{kind: names} from the saved records; a kind with nothing saved is empty."""
    from . import ready_records
    from .item_value import COMMODITIES
    from .refuel_ask import locations
    from .ship_facts import ship_list
    places={};bodies={};moons={}
    for row in locations(kb):
        kind=row.get('type');kind=kind.get('name') if isinstance(kind,dict) else None
        name=row['name']
        if not re.fullmatch(r"[A-Za-z][A-Za-z' \-]{2,30}",name):continue          # no codes such as HUR-L1 or numbered rocks
        if kind in ('Planet','Moon'):moons.setdefault(name.casefold(),name)
        if kind in ('Planet','Moon','LandingZone'):bodies.setdefault(name.casefold(),name)
        elif kind in ('Outpost','Manmade'):places.setdefault(name.casefold(),name)
    guns={}
    with kb.connect() as db:
        for row in ready_records.rows(db,'items_WeaponPersonal'):
            name=row.get('name')
            if isinstance(name,str) and re.fullmatch(r'[A-Za-z0-9\- ]{3,30}',name):guns.setdefault(name.casefold(),name)   # no quoted paint names
    return {'ship':said_ships(ship_list(kb)),'body':tuple(sorted(bodies.values())),'place':tuple(sorted(places.values())),'moon':tuple(sorted(moons.values())),
            'good':tuple(sorted(n.title() for n in COMMODITIES)),'gun':tuple(sorted(guns.values()))}


def extra(kb,seed=0):
    """(("answer", group, sentence, name), ...), mixed so that stopping at any point has tried a bit of everything."""
    names=records(kb);mix=random.Random(seed)
    out=[('answer',f'{kind.title()} names',template.format(name),name)
         for kind,templates in (('ship',SHIP),('body',BODY),('place',PLACE),('moon',MOON),('good',GOOD),('gun',GUN))
         for template in templates for name in names[kind]]
    mix.shuffle(out)
    return tuple(out)
