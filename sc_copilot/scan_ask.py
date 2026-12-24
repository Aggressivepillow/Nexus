"""Mining scan signatures: "what is a 9510 signature?" and "what's the signature of Quantainium?" (2026-12-24).

The scanner shows one number. Each kind of rock has its own base value and a group reads as base times the number of
rocks, so the number names the ore and the count. The table is community figures from game files: the MIT list in
github.com/Diftic/SC_Signature_Scanner (4.7), matching jokersgambit.org/mining (4.10.3) and
scminer.rocks/data/mineral-directory (5.0) when read on 2026-12-24. The Wiki records Nexus saves carry only a shared
class figure, so they can't answer this. Fixed table, no model, no network; nothing is read from the game.
"""
import re

SHIP={'Quantainium':3170,'Stileron':3185,'Savrilium':3200,'Ouratite':3370,'Riccite':3385,'Lindinium':3400,'Beryl':3540,
      'Taranite':3555,'Borase':3570,'Gold':3585,'Bexalite':3600,'Laranite':3825,'Aslarite':3840,'Titanium':3855,
      'Tungsten':3870,'Agricium':3885,'Torite':3900,'Hephaestanite':4180,'Tin':4195,'Quartz':4210,'Corundum':4225,
      'Copper':4240,'Silicon':4255,'Iron':4270,'Aluminum':4285,'Ice':4300}
# What shares one figure whatever it holds: (name, base, most in one group read as one signal).
OTHER=(('hand-mined gems',3000,25),('ground vehicle gems',4000,25),('salvage panels',2000,20))
GEMS={'aphorite':3000,'dolivine':3000,'hadanite':3000,'janalite':3000,'beradom':4000,'feynmaline':4000,'glacosite':4000}
MOST=6                  # rocks in one ship-mining cluster
SPELLING={'quantanium':'quantainium','quantainum':'quantainium','quantinium':'quantainium','aluminium':'aluminum'}
NOTE='Community figures for 4.10 and 5.0, not checked in your game.'

NUMBER=r'(?P<n>\d{1,2},\d{3}|\d{4,6})'
WORD=r'(?:(?:scan(?:ner|ning)?|radar|mining|rock) )?(?:signature|reading|signal)'
BY_NUMBER=tuple(re.compile(p) for p in (
    rf"(?:what(?:'s| is)? |which )?(?:rock |ore |one )?(?:is |has |gives )?(?:a |an |the )?{WORD} (?:of )?{NUMBER}(?: mean)?",
    rf"(?:what(?:'s| is| does)? )?(?:a |an |the )?{NUMBER} (?:{WORD}|rs)(?: mean)?",
    rf"(?:what|which) (?:rock|ore|mineral) is (?:a |an )?{NUMBER}",
    rf"(?:i(?:'m| am) (?:getting|reading|seeing) |i(?:'ve| have) got (?:a )?){NUMBER}(?: on (?:the )?(?:scan|scanner|radar))?(?:[, ]+what is (?:it|that))?",
    rf"rs {NUMBER}",
))
BY_NAME=tuple(re.compile(p) for p in (
    rf"(?:what(?:'s| is)? )?(?:the )?(?:{WORD}|rs)(?: value| number)? (?:of|for) (?P<ore>[a-z]+)",
    rf"(?:what(?:'s| is)? )?(?:the )?(?P<ore>[a-z]+)(?:'s)? (?:scan(?:ner|ning)? |radar |mining |rock )?(?:signature|rs)(?: value| number)?",
    rf"what (?:{WORD}|number) (?:is|does) (?P<ore>[a-z]+)(?: have| show| give)?",
))


def clean(text):
    t=' '.join(str(text).casefold().replace('\u2019',"'").split()).rstrip(' ?.!')
    return re.sub(r'^(?:(?:nexus|hey|ok|okay|so)[, ]+)+','',t)


def parse(text):
    """('number', 9510), ('ore', 'quantainium') or None. Pure."""
    if not isinstance(text,str) or len(text)>160:return None
    t=clean(text)
    for p in BY_NUMBER:
        if m:=p.fullmatch(t):return 'number',int(m['n'].replace(',',''))
    for p in BY_NAME:
        if m:=p.fullmatch(t):
            ore=SPELLING.get(m['ore'],m['ore'])
            if ore in GEMS or any(ore==n.casefold() for n in SHIP):return 'ore',ore
    return None


def rocks(n,what):return f'{n} {what} rock'+('s' if n!=1 else '')


def matches(value):
    """Ship ores first, then the groups that share one figure."""
    ore=[rocks(value//base,name) for name,base in SHIP.items() if value%base==0 and 1<=value//base<=MOST]
    rest=[f'{value//base} {name}' for name,base,most in OTHER if value%base==0 and 1<=value//base<=most]
    return ore,rest


def reply(text):
    ask=parse(text)
    if ask is None:return None
    kind,value=ask
    if kind=='ore':
        if value in GEMS:
            return f'{value.title()} reads {GEMS[value]:,} per gem, the same as the other {"hand-mined" if GEMS[value]==3000 else "ground vehicle"} gems. {NOTE}'
        name,base=next((n,b) for n,b in SHIP.items() if n.casefold()==value)
        return f'{name} reads {base:,} for one rock, {base*2:,} for two and {base*3:,} for three. {NOTE}'
    ore,rest=matches(value)
    if ore or rest:
        first=' or '.join(ore) if ore else ' or '.join(rest)
        also=f' It could also be {" or ".join(rest)}.' if ore and rest else ''
        return f'{value:,} is {first}.{also} {NOTE}'
    near=min(((abs(value-base*n),base*n,rocks(n,name)) for name,base in SHIP.items() for n in range(1,MOST+1)))
    return f'No rock I know reads exactly {value:,}. The nearest is {near[1]:,}, {near[2]}. {NOTE}'
