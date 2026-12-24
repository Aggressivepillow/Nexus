"""A short word about the ship the player just boarded: what it is for, a figure or two, or how its description
says it looks.

Owner request 2026-12-23. Every line comes from the saved ship record: figures are read from it and words about looks
or uses are quoted from its description, so nothing is made up and no model is asked. A ship without a record, or
without the fact, gets no remark. Each ship is spoken about once until Nexus is closed, and never in a fight
(reactions_qt.py decides that, with `trouble` for what only the game log reports).
"""
import random
import re

SETTLE=4        # seconds after boarding before speaking; the game's own message comes first
WAIT=120        # seconds a remark waits for a quiet moment
CALM=60         # seconds of quiet after trouble
# The welcome the owner likes (2026-12-23), the same warm lines as the plain boarding reaction.
GREETINGS=('She has missed you.','All yours, captain.','Good to have you back.')
TROUBLE=frozenset(('kill','ship-lost','injury','bleeding'))
LOOKS=re.compile(r'\b(?:sleek|silhouette|stylish|styling|elegan\w+|beautiful|aesthetic\w*|paint|livery|wings?|canopy|curve[sd]?|curves|angular|menacing|striking|'
                 r'shape[sd]?|good.looking|looks? (?:like|as))\b',re.I)


def number(value):
    return value if type(value) in (int,float) and 0<value<10**9 else None


def _english(value):
    value=value.get('en_EN') if isinstance(value,dict) else value
    return value if isinstance(value,str) else ''


def sentences(row):
    """Whole, short sentences of the record's English descriptions."""
    out=[]
    for key in ('game_description','description'):
        text=re.sub(r'\*[^*]{0,300}\*',' ',_english(row.get(key))[:4000])
        # The in-game description can start with "Manufacturer: ... Focus: ..." lines.
        text=' '.join(line for line in text.replace('\\n','\n').splitlines() if not re.match(r'\s*[\w ]{3,30}:\s',line) or len(line)>80)
        for part in re.split(r'(?<=[.!?])\s+(?=[A-Z])',' '.join(text.split())):
            if 30<=len(part)<=200 and part[-1] in '.!?' and not re.search(r'[<>{}\[\]~|]',part) and part not in out:out.append(part)
    return out


def names(row):
    maker=row.get('manufacturer');maker=maker.get('name') if isinstance(maker,dict) else ''
    found=[row.get('game_name'),row.get('name'),row.get('shipmatrix_name')]
    if isinstance(maker,str) and maker and isinstance(row.get('name'),str):
        found+=[maker+' '+row['name'],maker.split()[0]+' '+row['name']]
    return {' '.join(n.split()).casefold() for n in found if isinstance(n,str) and n.strip()}


def find(kb,name):
    """The record of the ship the game names, the ordinary one when showroom copies share the name. None if unsure."""
    from .ship_catalog import ships
    want=' '.join(str(name).split()).casefold()
    rows=[row for row in ships(kb) if want in names(row)] if want else []
    if len({row.get('name') for row in rows})>1:return None
    return min(rows,key=lambda row:len(str(row.get('class_name') or '')),default=None)


def facts(row):
    """Every remark this record can carry, each one sentence or two."""
    out=[]
    speed=row.get('speed') if isinstance(row.get('speed'),dict) else {}
    scm,top=number(speed.get('scm')),number(speed.get('max'))
    if scm and top:out.append(f'She does {scm:,.0f} metres a second in combat flight and {top:,.0f} flat out.')
    cargo=number(row.get('cargo_capacity'))
    if cargo:out.append(f'She has room for {cargo:,.0f} SCU of cargo.')
    crew=row.get('crew') if isinstance(row.get('crew'),dict) else {}
    most=number(crew.get('max'))
    if most:out.append('She is a one-seat ship.' if most==1 else f'She takes a crew of up to {most:.0f}.')
    shields=number(row.get('shield_hp'))
    if shields:out.append(f'Her shields are rated at {shields:,.0f} points.')
    text=sentences(row)
    looks=[s for s in text if LOOKS.search(s)]
    if looks:out.append('On her looks, the description says: '+looks[0])
    about=next((s for s in text if s not in looks),'')
    if about:out.append('The description says: '+about)
    return out


def remark(row,rng=random,warm=True):
    """The line to say for this record, or ''."""
    name=row.get('game_name') or row.get('name')
    if not isinstance(name,str) or not name.strip():return ''
    role=row.get('role')
    intro=f'Welcome aboard the {" ".join(name.split())[:60]}.'
    if warm:intro+=' '+rng.choice(GREETINGS)
    if isinstance(role,str) and role.strip():intro+=f' Her line of work: {" ".join(role.split())[:40].lower()}.'
    found=facts(row)
    if not found and 'line of work:' not in intro:return ''
    return intro+(' '+rng.choice(found) if found else '')


class Boarding:
    """Holds the one remark that is waiting to be said. covered: the last ship boarded has one, waiting or said."""
    def __init__(self,rng=random):
        self.rng=rng;self.said=set();self.waiting=None;self.troubled=None;self.seat=None;self.covered=False

    def board(self,row,now,warm=True):
        if not isinstance(row,dict):self.waiting=None;self.covered=False;return
        key=str(row.get('name')).casefold()
        if key in self.said or self.waiting is not None and self.waiting[0]==key:self.covered=True;return
        line=remark(row,self.rng,warm);self.covered=bool(line)
        self.waiting=(key,line,now,names(row)) if line else None

    def left(self,name):
        if self.waiting is not None and ' '.join(name.split()).casefold() in self.waiting[3]:self.waiting=None

    def trouble(self,now):
        self.troubled=now;self.waiting=None

    def due(self,now,*,fighting=False):
        """The line whose time has come, or ''. A fight drops it, unsaid, so a later boarding can say it."""
        if self.waiting is None:return ''
        _,line,since,_=self.waiting
        if fighting:self.troubled=now
        if self.troubled is not None and 0<=now-self.troubled<CALM or not 0<=now-since<=WAIT:self.waiting=None;return ''
        return line if now-since>=SETTLE else ''

    def done(self):
        if self.waiting is not None:self.said.add(self.waiting[0]);self.waiting=None
