"""Splitting a payout between the crew: "split 600k four ways", "split 1.2 million between 3 after 50k costs" (2026-12-24).

Pure sums on the figures the player says. Nothing is sent, saved or looked up; /op-split stays the saved version for operations.
"""
import re

WORDS={'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12}
SCALE={'k':1e3,'thousand':1e3,'grand':1e3,'m':1e6,'mil':1e6,'million':1e6}
_amount=lambda g:rf"(?P<{g}>\d{{1,3}}(?:,\d{{3}})+|\d+(?:\.\d+)?) ?(?P<{g}_scale>k|thousand|grand|mil|million|m)?(?: ?(?:a?uec|credits?))?"
PEOPLE=rf"(?P<people>\d{{1,3}}|{'|'.join(WORDS)})"
WAYS=rf"(?:(?:between|among|amongst) (?:the )?{PEOPLE}(?: of us)?(?: people| players| crew(?: members)?| ways)?|{PEOPLE.replace('people','ways')} ways)"
COSTS=rf"(?:[, ]+(?:after|minus|less|with) (?:(?:costs?|expenses) (?:of )?{_amount('cost')}|{_amount('cost2')}(?: (?:in |of )?(?:costs?|expenses|fees))?))?"
PATTERNS=tuple(re.compile(p) for p in (
    rf"(?:split|divide|share) {_amount('total')} {WAYS}{COSTS}",
    rf"(?:split|divide|share) {_amount('total')}{COSTS},? {WAYS}",
    rf"(?:what(?:'s| is) )?(?:each (?:person'?s )?(?:share|cut) of )?{_amount('total')} (?:split |divided |shared )?{WAYS}{COSTS}",
))


def parse(text):
    """(total, people, costs) or None. Pure."""
    if not isinstance(text,str) or len(text)>160:return None
    t=' '.join(text.casefold().replace('\u2019',"'").split()).rstrip(' ?.!')
    t=re.sub(r'^(?:(?:nexus|hey|ok|okay|so|please|can you|could you)[, ]+)+','',t)
    if not re.search(r'\b(?:split|divide|divided|share|shared|cut|ways)\b',t):return None
    for p in PATTERNS:
        m=p.fullmatch(t)
        if not m:continue
        g=m.groupdict();raw=g.get('people') or g.get('ways')
        def value(key):
            return round(float(g[key].replace(',',''))*SCALE.get(g.get(key+'_scale'),1)) if g.get(key) else 0
        total,people,costs=value('total'),WORDS.get(raw) or int(raw),value('cost') or value('cost2')
        if 2<=people<=100 and 0<total<=10**12 and 0<=costs<=10**12:return total,people,costs
    return None


def reply(text):
    ask=parse(text)
    if ask is None:return None
    total,people,costs=ask;left=total-costs
    if left<=0:return f'The costs of {costs:,} aUEC use up all of the {total:,} aUEC, so there is nothing to split.'
    share,over=divmod(left,people)
    head=f'{total:,} aUEC less {costs:,} in costs is {left:,}. ' if costs else ''
    tail=f' That leaves {over:,} aUEC over.' if over else ''
    return f'{head}{people} ways, that is {share:,} aUEC each.{tail} The game may take a fee when you send money, so check what arrives.'
