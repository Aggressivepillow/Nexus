"""The second part of the long voice check: the same kinds of question asked about every name in the saved records.

The fixed list (voice_sweep_list.py) is asked first and stays comparable between runs. These fill the rest of the hour,
in a new order each time, so later runs reach names that earlier ones did not.
"""
import random
import re

EDITION=re.compile(r'Wikelo|PYAM|Executive|Exec\b|BIS\b|Color|Orange Line|Special|Edition|IKTI|Command Module')

# The second set of wordings (2026-12-26); the first set is in tests/sweep_first_list.py and the git history.
SHIP=('how much does the {} cost','what is the price of the {}','who sells the {}','where do I get the {}','how much can the {} carry',
      'what is the cargo capacity of the {}','how many SCU does the {} hold','what is the top speed of the {}','how quick is the {}',
      'who builds the {}','what company makes the {}','how many crew does the {} need','how many people does it take to fly the {}',
      'how long is the {}','what are the dimensions of the {}','what guns does the {} have','what weapons are on the {}',
      'what shields are on the {}','which shield does the {} use','what quantum drive does the {} come with',
      'which quantum drive is on the {}','what is the {} used for','what is the {} good for','how much hull does the {} have',
      'what is the hull health of the {}','what is the claim time on a {}','how long does it take to claim a {}',
      'what is the pitch of the {}','tell me the stats on the {}','give me all the stats for the {}')
PLACE=('where is the closest refuel to {}','I need fuel near {}','where can I get repairs near {}','is there a hospital near {}','closest clinic to {}')
BODY=(*PLACE,'is it day or night at {}','is it dark at {}')
MOON=('what ores are on {}','what can you mine on {}')
GOOD=('who buys {}','what is the price of {}','how much does {} sell for')
GUN=('what does the {} cost','who sells the {}','how much damage does the {} do')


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
