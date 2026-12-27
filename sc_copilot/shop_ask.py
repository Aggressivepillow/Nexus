"""Shops for a kind of gear: "where can I buy armor?", "who sells ship weapons in Pyro?", "what can I buy at Area18?".

There is no shop list to download, but every item record carries the UEX community price reports that name the terminal, so
the shops are counted from those (read-only, offline). A shop that nobody reported is missing here, and the replies say where
the numbers come from. One named item ("where can I buy a P4-AR") stays with item_value.
"""
from .superseded import CURRENT
import json
import re
import sqlite3

from . import ready_records
from .item_value import MAX_BYTES,clean,LEAD,money,quotes,source_line,text

# word pattern, what to call it, item categories, optional test on the record
def _type(*words):return lambda r:any(w in _described(r) for w in words)
def _sub(*names):return lambda r:r.get('sub_type') in names
def _class(prefix):return lambda r:str(r.get('classification') or '').startswith(prefix)


def _described(record):
    rows=record.get('description_data')
    return next((str(d.get('value') or '').casefold() for d in rows if isinstance(d,dict) and d.get('name')=='Item Type'),'') if isinstance(rows,list) else ''


ARMOR=('Char_Armor_Helmet','Char_Armor_Torso','Char_Armor_Arms','Char_Armor_Legs')
CLOTHES=('Char_Clothing_Torso_0','Char_Clothing_Torso_1','Char_Clothing_Legs','Char_Clothing_Feet','Char_Clothing_Hands','Char_Clothing_Hat')
GUN=lambda r:r.get('sub_type') in ('Small','Medium','Large')and 'medical' not in _described(r)
KINDS=tuple((re.compile(p),label,cats,test) for p,label,cats,test in (
    (r"(?:(?:fps|body|personal|combat|space) )?armou?rs?(?: (?:sets?|pieces?|suits?|parts?))?|(?:a |full )?sets? of armou?r",'armor',ARMOR,None),
    (r"(?:armou?r )?helmets?",'helmets',('Char_Armor_Helmet',),None),
    (r"(?:armou?r )?(?:cores?|chest ?(?:plates?|pieces?)|torsos?)",'armor cores',('Char_Armor_Torso',),None),
    (r"armou?r arms|arm armou?r",'arm armor',('Char_Armor_Arms',),None),(r"armou?r legs|leg armou?r",'leg armor',('Char_Armor_Legs',),None),
    (r"back ?packs?",'backpacks',('Char_Armor_Backpack',),None),
    (r"under ?suits?|flight ?suits?|space ?suits?",'undersuits',('Char_Armor_Undersuit',),None),
    (r"ship (?:weapons?|guns?|cannons?|repeaters?)",'ship weapons',('WeaponGun',),None),
    (r"missiles?|torpedo(?:e)?s?",'missiles and torpedoes',('Missile',),None),(r"bombs?",'bombs',('Bomb',),None),
    (r"(?:ship )?shields?(?: generators?)?",'shield generators',('Shield',),None),(r"(?:ship )?coolers?",'coolers',('Cooler',),None),
    (r"(?:ship )?power ?plants?",'power plants',('PowerPlant',),None),(r"(?:quantum|qt) drives?",'quantum drives',('QuantumDrive',),None),
    (r"(?:ship )?(?:components?|parts)",'ship components',('Shield','Cooler','PowerPlant','QuantumDrive','Radar'),None),
    (r"(?:ship )?radars?",'radars',('Radar',),None),(r"jump drives?",'jump drives',('JumpDrive',),None),
    (r"(?:hand ?held )?tractor beams?(?: attachments?)?",'tractor beams',('TractorBeam','WeaponPersonal','WeaponAttachment','SalvageHead'),lambda r:'tractor beam' in str(r.get('name')).casefold() and 'battery' not in str(r.get('name')).casefold()),
    (r"mining (?:lasers?|heads?)",'mining lasers',('WeaponMining',),None),(r"mining modules?",'mining modules',('MiningModifier',),None),
    (r"mining gadgets?",'mining gadgets',('Gadget',),None),(r"salvage heads?",'salvage heads',('SalvageHead',),None),
    (r"(?:gun |weapon )?(?:attachments?|scopes?|sights?|suppressors?|silencers?)",'weapon attachments',('WeaponAttachment',),_sub('IronSight','Barrel','BottomAttachment')),
    (r"(?:ammo|ammunition|magazines?|mags?)",'magazines and ammo',('WeaponAttachment',),_sub('Magazine')),
    (r"multi-?tool attachments?",'multi-tool attachments',('WeaponAttachment',),_sub('Utility')),
    (r"(?:assault )?rifles?",'rifles',('WeaponPersonal',),lambda r:_described(r) in ('assault rifle','rifle')),
    (r"sniper(?: rifle)?s?",'sniper rifles',('WeaponPersonal',),_type('sniper')),(r"(?:hand ?guns?|pistols?)",'pistols',('WeaponPersonal',),_type('pistol')),
    (r"shot ?guns?",'shotguns',('WeaponPersonal',),_type('shotgun')),(r"smgs?|submachine guns?",'SMGs',('WeaponPersonal',),_type('smg')),
    (r"lmgs?|(?:light )?machine guns?",'light machine guns',('WeaponPersonal',),_type('lmg')),
    (r"(?:(?:fps|personal|hand ?held) )?(?:weapons?|guns?|firearms?)",'personal weapons',('WeaponPersonal',),GUN),
    (r"(?:med(?: ?kits?| ?packs?|ical (?:supplies|items|gear))|medicine|healing items)",'medical items',('FPS_Consumable',),_class('FPS.Consumable.Medical')),
    (r"shoes|boots",'shoes',('Char_Clothing_Feet',),None),(r"hats?|caps?",'hats',('Char_Clothing_Hat',),None),(r"gloves",'gloves',('Char_Clothing_Hands',),None),
    (r"jackets?|coats?",'jackets',('Char_Clothing_Torso_1',),None),(r"pants|trousers",'pants',('Char_Clothing_Legs',),None),
    (r"clothes|clothing|outfits?",'clothing',CLOTHES,None),(r"(?:food|something to eat|snacks?|meals?)",'food',('Food',),None),
    (r"(?:water|drinks?|something to drink)",'drinks',('Drink',),None),(r"(?:food (?:and|or) (?:water|drinks?))",'food and drinks',('Food','Drink'),None),
    (r"(?:ship )?paints?|liver(?:y|ies)|ship skins?",'ship paints',('Paints',),None),
))
SECTIONS=(('armor',ARMOR+('Char_Armor_Backpack','Char_Armor_Undersuit')),('personal weapons',('WeaponPersonal','WeaponAttachment')),('medical items',('FPS_Consumable',)),('clothing',CLOTHES),
          ('food and drinks',('Food','Drink')),('ship weapons',('WeaponGun','Missile','MissileLauncher','Bomb')),('ship components',('Shield','Cooler','PowerPlant','QuantumDrive','Radar','JumpDrive')),
          ('mining and salvage gear',('WeaponMining','MiningModifier','Gadget','SalvageHead','SalvageModifier','TractorBeam')))
X=r"(?P<x>[\w' -]{2,60}?)";AT=r"(?: (?:in|at|on|around|near|for sale (?:in|at|on)) (?P<at>[\w' .-]{2,40}))?"
WHERE=tuple(re.compile(p+AT) for p in (
    r"(?:where|how) (?:can|could|do|should|would|to) (?:i |we |you )?(?:buy|get|find|purchase|pick up|shop for) "+X,r"where (?:to|i can|can one) (?:buy|get|find) "+X,
    r"(?:who|what (?:shops?|stores?|places?|stations?|terminals?)|which (?:shops?|stores?|places?|stations?|terminals?)) (?:sells?|has|have|stocks?|carr(?:y|ies)) "+X,
    r"(?:what is |where is |what are |where are )?(?:the )?(?:best|cheapest|nearest|closest) (?:place|places|shop|shops|store|spot) (?:to (?:buy|get)|for|that sells?) "+X,
    r"(?:is there (?:a|an|any)|are there any|where is (?:a|an|the)|where are the|(?:list|show)(?: me)?(?: the)?(?: all)?) "+X+r" (?:shops?|stores?|sellers?|vendors?)",
    r"what is the cheapest "+X,r"cheapest "+X))
PLACE=tuple(re.compile(p) for p in (
    r"what (?:can|could) (?:i|we) buy (?:at|in|on) (?P<at>.+)",r"(?:what|which) (?:shops?|stores?) (?:are|is) (?:there )?(?:at|in|on) (?P<at>.+)",
    r"(?:what|which) (?:shops?|stores?) (?:does|do) (?P<at>.+) have",r"(?:shops|stores) (?:at|in|on) (?P<at>.+)",r"(?:does|is there) (?P<at>.+) have (?:any )?shops"))
WEIGHT=re.compile(r"\b(light|medium|heavy)\b ?");FILLER=re.compile(r"^(?:(?:a|an|the|some|any|my|new|good|better|cheap|cheapest|decent|more|me|myself|full|for|of|first)\s+)+")
HERE=re.compile(r"\s+(?:near(?:by)?(?: me| here| us)?|close by|around here|here|right now|please|in game|for (?:auec|cheap)|from|with auec)$")
SYSTEMS=('Stanton','Pyro','Nyx');SYSTEM_WORDS=frozenset(w for s in SYSTEMS for w in (s.casefold(),s.casefold()+'system'))
GENERIC=re.compile(r"^(?:fps )?(?:(armor|guns|weapons & armor|ship weapons|ship parts|cargo|clothing|pharmacy|medical|refinery|tools & supplies)(?: shop)?|shop(?: terminal)?)$",re.I)


def kind(words):
    """(label, categories, test, weight) for "heavy armor" or "ship weapons", else None."""
    words=words.strip(' ,"\'');weight=WEIGHT.search(words)
    for candidate in ((words,None),(WEIGHT.sub('',words,count=1).strip(),weight and weight[1])):
        phrase=FILLER.sub('',candidate[0]).strip()
        for pattern,label,cats,test in KINDS:
            if pattern.fullmatch(phrase) and (candidate[1] is None or cats[0].startswith('Char_Armor_') and label!='undersuits'):return label,cats,test,candidate[1]
    return None


def parse(question):
    """{'kind','at','cheapest'} or {'kind':None,'at'} for "what can I buy at Area18", else None. Pure."""
    t=clean(question)
    if not t or t.startswith('/') or len(t)>160:return None
    t=LEAD.sub('',t,count=1).strip(' ,')
    near=False
    while (cut:=HERE.sub('',t))!=t:near=near or bool(re.search(r'\bnear|close|around|here\b',t[len(cut):]));t=cut
    for pattern in PLACE:
        m=pattern.fullmatch(t)
        if m:return {'kind':None,'at':m['at'].strip(),'cheapest':False,'near':near}
    for pattern in WHERE:
        m=pattern.fullmatch(t)
        if m and (found:=kind(m['x'])):return {'kind':found,'at':(m['at'] or '').strip() or None,'cheapest':'cheap' in t,'near':near}
    return None


def squash(value):return re.sub(r'[^0-9a-z]','',str(value).casefold())


def shop_name(names,location):
    """One readable name from the spellings a terminal is reported under: "Cubby Blast - Area 18", "Cubby Area 18"."""
    full=min((n for n in names if ' - ' in n),key=lambda n:(-len(n),n),default=None)
    name=full.split(' - ')[0].strip() if full else min(names,key=lambda n:(len(n),n)).strip()
    # "FPS Armor Tressler", "Ellroy's Everus": the end only repeats the place.
    name=re.sub(r'\s*\([^()]*\)$|\s+P[SP]S[A-Z]$','',name).strip()
    words=name.split()
    while len(words)>1 and squash(words[-1]) and squash(words[-1]) in squash(location):words.pop()
    name=' '.join(words).strip(' -')
    if squash(name)==squash(location):return location
    return ('the '+GENERIC.sub(lambda m:(m[1] or '')+' shop',name).strip() if GENERIC.match(name) else name)+f' at {location}'


def reports(db,categories,test=None,weight=None,name_like=None):
    """Shop key -> {'names','location','system','items':{item: price}} from the newest patch's purchase reports."""
    marks=','.join('?'*len(categories));params=['items_'+c for c in categories]
    sql=f'SELECT name,body FROM records WHERE category IN ({marks}) AND {CURRENT}'
    if name_like:sql+=' AND instr(lower(body),?)>0';params.append(name_like)
    shops={};names={};latest=None
    def saved():
        if ready_records.loaded(db):
            found=[e for c in dict.fromkeys(categories) for e in ready_records.entries(db,'items_'+c)]
            for _,name,size,record in sorted(found,key=lambda e:-e[0])[:20000]:
                if size<=MAX_BYTES:yield name,record
            return
        for name,raw in db.execute(sql+' ORDER BY rowid DESC LIMIT 20000',params):
            if '"purchase"' not in raw or len(raw)>MAX_BYTES:continue
            try:record=json.loads(raw)
            except ValueError:continue
            if isinstance(record,dict):yield name,record
    for name,record in saved():
        listed=record.get('uex_prices');listed=listed.get('purchase') if isinstance(listed,dict) else None
        for q in listed if isinstance(listed,list) else []:
            if isinstance(q,dict) and text(q.get('terminal_code')) and text(q.get('terminal_name'),200):names.setdefault(q['terminal_code'].strip(),set()).add(q['terminal_name'].strip())
        if test is not None and not test(record) or weight and weight not in _described(record):continue
        priced,info=quotes(record,'price_buy')
        if not priced:continue
        if info and (latest is None or _patch(info[0])>_patch(latest[0]) or info[0]==latest[0] and (info[1] or '')>(latest[1] or '')):latest=info
        known={(t,s) for _,t,s in priced}
        for q in listed if isinstance(listed,list) else []:
            place=q.get('starmap_location') if isinstance(q,dict) and isinstance(q.get('starmap_location'),dict) else {}
            terminal=text(q.get('terminal_name') if isinstance(q,dict) else None,200);system=text(place.get('star_system_name'))
            if q.get('game_version')!=info[0] or (terminal,system) not in known or not isinstance(q.get('price_buy'),(int,float)) or q['price_buy']<=0:continue
            key=text(q.get('terminal_code')) or terminal
            shop=shops.setdefault((key,info[0]),{'names':names.setdefault(key,{terminal}),'location':text(place.get('name')) or terminal,'system':system,'items':{},'inside':text(place.get('parent_name'))})
            shop['items'][name]=min(q['price_buy'],shop['items'].get(name,float('inf')))
    # Reports from an older patch say nothing about today's stock once a newer patch has reports.
    return [s for (_,patch),s in shops.items() if latest and patch==latest[0]],latest


def _patch(version):return [int(p) for p in re.findall(r'\d+',str(version))]


def inside(shop,at):
    want=squash(at)
    if not want:return True
    if want in SYSTEM_WORDS:return want.removesuffix('system')==squash(shop['system'])   # "Pyro Gateway" is a station in Stanton
    return want in squash(shop['location']) or want in squash(shop['inside'] or '') or any(want in squash(n) for n in shop['names'])


def titled(shop):return shop_name(shop['names'],shop['location'])+(f" ({shop['system']})" if shop['system'] else '')


def count(n):return f'{n} item'+('' if n==1 else 's')


def join(items):return items[0] if len(items)==1 else ', '.join(items[:-1])+' and '+items[-1]


def top(value):return value[:1].upper()+value[1:]


def shops_reply(db,ask):
    label,cats,test,weight=ask['kind'];label=f'{weight} {label}' if weight else label
    found,info=reports(db,cats,test,weight)
    if not found:
        return (f"I have no shop reports for {label}. It may only come as loot, a reward or a pledge item, or the item records aren't downloaded yet "
                '(Knowledge tab, Acquire initial knowledge).')
    lines=[];at=ask['at']
    here=[s for s in found if inside(s,at)] if at else found
    if at and not here:lines.append(f'No shop at {at} is reported to sell {label}. Elsewhere:');here=found
    ranked=sorted(here,key=lambda s:(-len(s['items']),titled(s)))
    if ask['cheapest']:
        deals=sorted({(p,i):s for s in ranked for i,p in s['items'].items()}.items(),key=lambda d:d[0])[:3]
        lines.append(f'Cheapest {label}: '+'; '.join(f'{item}, {money(price)} at {titled(shop)}' for (price,item),shop in deals)+'.')
        return '\n'.join(lines+[source_line(info)])
    best=ranked[0]
    lines.append(f"{top(titled(best))} has the widest choice of {label}: {count(len(best['items']))}.")
    systems=[s for s in dict.fromkeys((*SYSTEMS,*(r['system'] for r in ranked if r['system']))) if any(r['system']==s for r in ranked)]
    if len(systems)>1:
        for system in systems:
            rows=[r for r in ranked if r['system']==system and r is not best][:2]
            if rows:lines.append(f'In {system}: '+join([re.sub(r' \([^()]*\)$','',titled(r))+f" ({len(r['items'])})" for r in rows])+'.')
    elif ranked[1:]:lines.append('Also '+join([re.sub(r' \([^()]*\)$','',titled(r))+f" ({len(r['items'])})" for r in ranked[1:4]])+'.')
    prices=[p for s in here for p in s['items'].values()];cheap=min(((p,i,s) for s in here for i,p in s['items'].items()),key=lambda c:(c[0],c[1]))
    if min(prices)<max(prices):lines.append(f'Prices run from {money(min(prices))} ({cheap[1]}) to {money(max(prices))}.')
    if ask['near']:lines.append("I can't tell which of these is closest to you, so name a place or system to narrow it down.")
    return '\n'.join(lines+[source_line(info)])


def place_reply(db,ask):
    at=ask['at'];found=[];info=None
    if len(squash(at))<3 or squash(at) in SYSTEM_WORDS:return None
    for label,cats in SECTIONS:
        rows,seen=reports(db,cats,name_like='"purchase"');info=info or seen
        found+=[(label,s) for s in rows if inside(s,at)]
    if not found:return None
    places=sorted({(s['location'],s['system']) for _,s in found if s['system']} or {(s['location'],None) for _,s in found},key=str)
    if len(places)>3:return None   # too vague a name to answer for one place
    shops={}
    for label,s in found:shops.setdefault(shop_name(s['names'],s['location']),{})[label]=len(s['items'])
    title=join([p+(f' ({s})' if s else '') for p,s in places]);lines=[f'Shops reported at {title}:']
    for name,sold in sorted(shops.items(),key=lambda r:-sum(r[1].values()))[:8]:
        if len(places)==1 and name.endswith(' at '+places[0][0]):name=name[:-len(' at '+places[0][0])]
        lines.append(f'{top(name)}: '+', '.join(f'{label} ({n})' for label,n in sorted(sold.items(),key=lambda r:-r[1])[:3])+'.')
    return '\n'.join(lines+[source_line(info)])


def reply(kb,question):
    """The answer, or None when text is not a shop question or names a place without any reported shop."""
    ask=parse(question)
    if ask is None:return None
    try:
        with kb.connect() as db:return shops_reply(db,ask) if ask['kind'] else place_reply(db,ask)
    except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError) as exc:   # damaged local data must not break the conversation
        return f'I could not read the local shop data ({type(exc).__name__}). Try refreshing knowledge in Diagnostics.'
