"""Lists of ships by maker, money, price and size: "what does Drake make", "what ship can I buy with 1 million aUEC",
"what is the most expensive ship", "smallest ship with a bed".

ship_pick hands the model a few ships for "best fighter"; these questions have one right answer in the saved ship records, so
they are answered from them without a model (answer check 2026-12-23: makers got wall posters, budgets got nothing). Shop
prices are UEX player reports. Read-only local records.
"""
import re

from .item_value import LEAD,clean,money,quotes,source_line,where
from .ship_catalog import number,ships
from . import ready_records
from .ship_pick import EDITION,JOBS,JOB_MEASURE,fight,flyable,nested,newest_of,value_of

MAKERS=(('Anvil Aerospace','anvil'),('Roberts Space Industries','rsi|roberts space industries'),('Drake Interplanetary','drake'),('Aegis Dynamics','aegis'),
        ('Musashi Industrial and Starflight Concern','misc|musashi(?: industrial)?'),('Origin Jumpworks','origin'),('Argo Astronautics','argo'),('Crusader Industries','crusader(?: industries)?'),
        ('Mirai','mirai'),('Kruger Intergalactic','kruger'),('Esperia','esperia'),('Tumbril Land Systems','tumbril'),('Consolidated Outland','consolidated outland|consolidated|cnou'),
        ('Greycat Industrial','greycat'),('Gatac Manufacture','gatac'),('Aopoa','aopoa'),('Banu Souli','banu'))
MAKER=r"(?P<maker>"+'|'.join(w for _,w in MAKERS)+r")(?: (?:interplanetary|aerospace|dynamics|jumpworks|astronautics|intergalactic|manufacture|land systems|industrial))?"
WHAT=r"(?:ships?|vehicles?|ships and vehicles|spaceships?)"
BY_MAKER=tuple(re.compile(p) for p in (
    rf"(?:what|which)(?: {WHAT})? (?:does|do|did|has|have) {MAKER} (?:make|build|sell|manufacture|made|built|have)",
    rf"(?:what|which) {WHAT} (?:are|is) (?:made|built|manufactured) by {MAKER}",rf"(?:what|which) {MAKER} {WHAT} (?:are there|exist|can i (?:buy|get))",
    rf"(?:list|show|name)(?: me)?(?: all)?(?: the| of the)? {MAKER} {WHAT}",rf"(?:list|show|name)(?: me)?(?: all)?(?: the)? {WHAT} (?:made |built )?(?:by|from) {MAKER}",
    rf"how many {WHAT} (?:does|do) {MAKER} (?:make|have|build)"))
AMOUNT=r"(?P<n>\d[\d,]*(?:\.\d+)?)\s*(?P<scale>k|thousand|grand|mil|million|m)?(?: ?(?:a?uec|credits?))?"
SHIPS=r"(?:(?P<job>[a-z ]{0,30}?) ?)?(?:ships?|fighters?|haulers?|freighters?|spaceships?)(?: for (?P<use>(?!under|about|around)[a-z]{3,20}(?: cargo| ore)?))?"
BUDGET=tuple(re.compile(p) for p in (
    rf"(?:what|which) {SHIPS} (?:can|could|should) i (?:buy|get|afford) (?:with|for|under)(?: (?:about|around))? {AMOUNT}",
    rf"what (?:can|could) i (?:buy|get|afford) (?:with|for)(?: (?:about|around))? {AMOUNT}",
    rf"(?:what is |what are |which is )?(?:the |a )?(?:best|good|better|top) {SHIPS} (?:i can (?:buy|get|afford) )?(?:for |with )?(?:under|below|less than|for|with|up to|around)(?: (?:under|about|around))? {AMOUNT}",
    rf"i have {AMOUNT},? (?:what|which) {SHIPS} (?:can|could|should) i (?:buy|get|afford)"))
EXTREME=re.compile(r"(?:what is |which is |what are |which |what )?(?:the )?(?P<a>most expensive|priciest|dearest|cheapest|smallest|biggest|largest|least expensive) (?P<job>[a-z ]{0,24}?)(?:space)?ships?"
                   r"(?P<bed> (?:with|that has|which has|you can sleep in)(?: (?:a|one))?(?: beds?)?)?(?: (?:to buy|there is|in the verse|i can buy))?(?: (?P<cash>in|for) (?:a?uec|credits))?")
SELL=re.compile(r"(?:where|how) (?:can|do|could) i sell (?:my|a|this) (?:ship|fighter|spaceship)|can i sell (?:my|a|this) (?:ship|fighter|spaceship)|can (?:you|ships) (?:sell|be sold)(?: ships| your ship)?")
# "Who makes the Cutlass Black": one fact, said as it stands (answer check 2026-12-23: the model added "No other details needed").
MADE_BY=(re.compile(r"(?:who|what company|which company|what manufacturer|which manufacturer) (?:makes|made|builds|built|manufactures) (?:the |a |an )?(?P<x>[\w' .-]{2,60})"),
         re.compile(r"who (?:is|are) (?:the )?(?P<x>[\w' .-]{2,60}) (?:made|built) by"))
MOST=14


def amount(m):
    return float(m['n'].replace(',',''))*{'k':1e3,'t':1e3,'g':1e3,'m':1e6}.get((m['scale'] or '')[:1],1)


def parse(question):
    """('made', words naming a ship) | ('maker', name) | ('budget', aUEC, job words) | ('extreme', which, bed, cash) | ('sell',) | None. Pure."""
    t=clean(question)
    if not t or t.startswith('/') or len(t)>160:return None
    t=re.sub(r'\s+(?:please|right now)$','',LEAD.sub('',t,count=1).strip(' ,'))
    t=re.sub(r'\ba million\b','1 million',t);t=re.sub(r'\bhalf 1 million\b','500000',t)
    if SELL.fullmatch(t):return ('sell',)
    for pattern in MADE_BY:
        if m:=pattern.fullmatch(t):return 'made',m['x'].strip()
    for pattern in BY_MAKER:
        if m:=pattern.fullmatch(t):return 'maker',next(n for n,w in MAKERS if re.fullmatch(w,m['maker']))
    for pattern in BUDGET:
        if (m:=pattern.fullmatch(t)) and amount(m)>=1000:
            job=' '.join(filter(None,((m[k] or '').strip() for k in ('job','use') if k in m.groupdict())))
            if re.search(r'\bfighters?\b',t):job='combat'
            elif re.search(r'\b(?:haulers?|freighters?)\b',t):job='cargo'
            return 'budget',amount(m),job
    if (m:=EXTREME.fullmatch(t)) and not (m['job'] or '').strip():
        # "Biggest ship" and "cheapest ship" without more stay with ship_pick, which weighs beds, cargo and the pledge price.
        which=m['a'];bed=bool(m['bed']) and bool(re.search(r'bed|sleep',m['bed']))
        if m['bed'] and not bed:return None
        if which in ('most expensive','priciest','dearest','smallest') or bed or m['cash']:return 'extreme',which,bed,bool(m['cash'])
    return None


def families(names):
    """["Cutlass (Black, Blue)", "Corsair"]: versions of one ship together. Pure."""
    groups={}
    for name in sorted(set(names),key=str.casefold):groups.setdefault(name.split(' ')[0],[]).append(name)
    out=[]
    for first,members in groups.items():
        rest=[m[len(first)+1:] or 'standard' for m in members]
        out.append(members[0] if len(members)==1 else f'{first} ({", ".join(rest[:5])}'+(f' and {len(rest)-5} more' if len(rest)>5 else '')+')')
    return out


def status(row):
    value=row.get('production_status');return value.get('en_EN') if isinstance(value,dict) else value


def price(row):
    buys,info=quotes(row,'price_buy');return (buys[0],info) if buys else (None,None)


def tagged(row):
    """"Cutlass Black, 2,010,960 aUEC at New Deal (Stanton)"."""
    buy,_=price(row);return f'{row["name"]}, {money(buy[0])} at {where(buy[1],buy[2])}'


def newest(infos):
    infos=[i for i in infos if i];return max(infos,key=lambda i:i[1] or '') if infos else None


def reply(kb,question):
    """The answer, or None when text is no such question or no ship records are saved."""
    ask=parse(question)
    if ask is None:return None
    if ask[0]=='made':
        from .stat_ask import ship
        with kb.connect() as db:
            row=ship(db,ask[1]);name=row['name'] if isinstance(row,dict) else None
            if isinstance(row,list):          # one maker for the whole family answers without asking which
                kin=[r for r in ready_records.rows(db,'ships') if r.get('name') in row]
                made={r['manufacturer'].get('name') for r in kin if isinstance(r.get('manufacturer'),dict)}
                if len(made)==1:row={'manufacturer':{'name':made.pop()}};name=ask[1].strip().title()
        maker=row.get('manufacturer') if isinstance(row,dict) else None;maker=maker.get('name') if isinstance(maker,dict) else None
        return f'{maker[:80]} makes the {name[:100]}.' if isinstance(maker,str) and maker.strip() else None
    if ask[0]=='sell':return "You can't sell a ship for aUEC. One bought with real money can only be melted for store credit on the RSI website. Cargo, parts and loot are what sells: ask me where to sell one of those."
    rows=[r for r in newest_of(list(ships(kb))) if not EDITION.search(r['name'])]
    if not rows:return None
    if ask[0]=='maker':
        made=[r for r in rows if not r['name'].endswith(' Module') and isinstance(r.get('manufacturer'),dict) and r['manufacturer'].get('name')==ask[1]]
        if not made:return None
        flying=families([r['name'] for r in made if r.get('is_spaceship') is True]);ground=families([r['name'] for r in made if r.get('is_spaceship') is not True])
        text=f'{ask[1]} makes ';parts=[]
        for label,group in (('ships',flying),('ground vehicles and other craft' if flying else 'vehicles',ground)):
            if group:parts.append(f'these {label}: '+', '.join(group[:MOST])+(f', and {len(group)-MOST} more' if len(group)>MOST else ''))
        return text+'. Also '.join(parts)+'.\nVersions of one ship are in brackets. Special editions are left out.'+(' Not all of them can be flown yet.' if any(status(r) not in (None,'flight-ready') for r in made) else '')
    if ask[0]=='extreme':
        _,which,bed,_cash=ask;small=which=='smallest';dear=which in ('most expensive','priciest','dearest')
        pool=[r for r in rows if flyable(r) and (not bed or nested(r,'seating','beds'))]
        if small or which in ('biggest','largest'):
            pool=sorted((r for r in pool if nested(r,'sizes','length')),key=lambda r:(nested(r,'sizes','length'),r['name']),reverse=not small)
            if not pool:return None
            show=lambda r:f'{r["name"]}, {nested(r,"sizes","length"):g} m long'
            return f'The {which} ship{" with a bed" if bed else ""} is the {show(pool[0])}. Next: '+'; '.join(show(r) for r in pool[1:4])+'.\nBy length, among ships you can fly with their own quantum drive.'
        priced=sorted((r for r in pool if price(r)[0]),key=lambda r:(price(r)[0][0],r['name']),reverse=dear)
        if not priced:return 'I have no reported shop prices for ships yet.'
        text=f'The {which} ship{" with a bed" if bed else ""} you can buy for aUEC is the {tagged(priced[0])}. Next: '+'; '.join(f'{r["name"]} {money(price(r)[0][0])}' for r in priced[1:4])+'.'
        pledged=sorted((r for r in pool if number(r.get('msrp'))),key=lambda r:-r['msrp'])
        if dear and pledged:text+=f' With real money it is the {pledged[0]["name"]}, ${pledged[0]["msrp"]:,g}.'
        return text+'\n'+source_line(price(priced[0])[1])
    _,cash,job=ask
    can=[r for r in rows if flyable(r) and price(r)[0] and price(r)[0][0]<=cash]
    every=[r for r in rows if flyable(r) and price(r)[0]]
    if not every:return 'I have no reported shop prices for ships yet.'
    if not can:
        low=min(every,key=lambda r:price(r)[0][0]);return f'{money(cash)} does not buy a ship yet. The cheapest is the {tagged(low)}. You could rent one until then.\n'+source_line(price(low)[1])
    lines=[f'{money(cash)} buys {len(can)} ship'+('' if len(can)==1 else 's')+' with their own quantum drive.' if len(can)>1 else f'{money(cash)} buys one ship with its own quantum drive.']
    wanted=next((j for j in JOBS if j[0]!='combat' and j[1].search(job)),None)
    if wanted:
        fit=sorted((r for r in can if wanted[2].search(str(r.get('role'))) and value_of(r,JOB_MEASURE[wanted[0]])),key=lambda r:(-value_of(r,JOB_MEASURE[wanted[0]]),price(r)[0][0]))
        if not fit:return f'No {wanted[0]} ship is reported for {money(cash)} or less.\n'+source_line(newest(price(r)[1] for r in can))
        from .ship_pick import MEASURES
        return (f'For {wanted[0]} with {money(cash)}: {tagged(fit[0])}.'+(' Next: '+'; '.join(f'{r["name"]} {money(price(r)[0][0])}' for r in fit[1:4])+'.' if fit[1:] else '')
                +f'\nRanked by {MEASURES[JOB_MEASURE[wanted[0]]][1]}. '+source_line(newest(price(r)[1] for r in can)))
    haul=sorted((r for r in can if number(r.get('cargo_capacity'))),key=lambda r:(-r['cargo_capacity'],price(r)[0][0]))
    guns=sorted((r for r in can if fight(r) and re.search('fighter|interceptor',str(r.get('role')),re.I)),key=lambda r:-fight(r))
    top=sorted(can,key=lambda r:(-price(r)[0][0],r['name']))
    if haul and not re.search('combat|fight|bount',job):lines.append(f'Most cargo: {tagged(haul[0])} ({haul[0]["cargo_capacity"]:g} SCU).')
    if guns and not re.search('cargo|haul|trad',job):lines.append(f'Strongest fighter: {tagged(guns[0])}.'+(' It is flown by one person.' if nested(guns[0],'crew','min')==1 else ''))
    lines.append('Dearest you can afford: '+'; '.join(f'{r["name"]} {money(price(r)[0][0])}' for r in top[:3])+'.')
    return '\n'.join(lines+['Fighters are compared by gun damage, hull and shields with stock parts. '+source_line(newest(price(r)[1] for r in can))])
