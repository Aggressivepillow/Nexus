"""FPS weapons in plain words: "best sniper rifle", "what SMG should I use?", "best FPS weapon".

Ranks the saved Wiki weapon records (standard versions, not paint variants) by one stated number: damage per shot for
sniper rifles, crossbows and launchers, damage per second for the rest. Recoil, spread, armor and time to kill are not
in the ranking, and the reply says so. Local records only; no model is called and nothing is sent to the game.
"""
import re
from . import ready_records
from .item_value import money,quotes,where
from .ship_catalog import number

SPOKEN=2;TYPED=5
# type -> (what the player says, the record's weapon types, rank by damage per shot)
TYPES={'sniper rifles':(r"snipers?(?: rifles?)?|marksman rifles?",('sniper rifle',),True),
       'shotguns':(r"shotguns?",('shotgun',),False),
       'SMGs':(r"smgs?|sub-?machine ?guns?",('smg',),False),
       'LMGs':(r"[lh]mgs?|(?:light |heavy )?machine ?guns?",('lmg','hmg'),False),
       'pistols':(r"pistols?|sidearms?|handguns?",('pistol',),False),
       'rifles':(r"(?:assault |battle )?rifles?|ars?",('assault rifle','rifle'),False),
       'launchers':(r"(?:rocket |missile |grenade )?launchers?|railguns?|anti[- ]vehicle weapons?",('launcher','missile launcher','grenade launcher','railgun'),True)}
PRIMARY=r"(?:fps |personal |ground |infantry )(?:weapons?|guns?)"
WORDS=[(name,re.compile(r"\b(?:"+said+r")\b")) for name,(said,_,_) in TYPES.items()]+[('weapons',re.compile(r"\b"+PRIMARY+r"\b"))]
BEST=re.compile(r"\b(?:best|strongest|top|good|highest damage|most powerful|recommend(?:ed)?)\b|^(?:what|which) .{2,40} should (?:i|we) (?:use|buy|get|carry|bring)\b")
# Ship guns, attachments, crafting, shops and ownership are other questions.
OTHER=re.compile(r"\b(?:ships?|turrets?|size \d|s\d|scopes?|optics?|attachments?|barrels?|blueprints?|craft(?:ing)?|where|sell|my|mission|loadout|armou?r|ammo)\b")


def clean(text):
    t=re.sub(r'\s+',' ',text.casefold().replace('\u2019',"'").strip())
    return re.sub(r'^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you |tell me |show me )*','',t,count=1).rstrip('?.! ')


def parse(text):
    """{'type': a TYPES key or 'weapons'} for a "best FPS weapon" question, else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160:return None
    t=clean(text)
    if t.startswith('/') or OTHER.search(t):return None
    kind=next((name for name,pattern in WORDS if pattern.search(t)),None)
    return {'type':kind} if kind and BEST.search(t) else None


def patch(value):
    return [int(p) for p in re.findall(r'\d+',value if isinstance(value,str) else '')[:6]]


def weapons(kb):
    """Newest standard record per weapon name with usable damage numbers."""
    newest={}
    with kb.connect() as db:
        for row in ready_records.rows(db,'items_WeaponPersonal'):
            if not isinstance(row.get('name'),str) or row.get('is_base_variant') is False:continue
            old=newest.get(row['name'].casefold())
            if old is None or patch(row.get('version'))>patch(old.get('version')):newest[row['name'].casefold()]=row
    return list(newest.values())


def figures(row):
    """(type, damage per second, damage per shot) from the record; None where missing."""
    gun=row.get('personal_weapon') if isinstance(row.get('personal_weapon'),dict) else {}
    damage=gun.get('damage') if isinstance(gun.get('damage'),dict) else {}
    kind=gun['type'].casefold() if isinstance(gun.get('type'),str) else ''
    return kind,number(damage.get('dps_total')) or None,number(damage.get('alpha_total')) or None


def details(row):
    kind,dps,shot=figures(row);gun=row.get('personal_weapon') if isinstance(row.get('personal_weapon'),dict) else {};parts=[]   # a knife has no gun figures
    if shot:parts.append(f'{shot:,g} per shot')
    # A one-round launcher has no meaningful rate; the record's figure divides by the fire rate alone.
    if dps and (number(gun.get('magazine_size')) or 0)>1:parts.append(f'{dps:,.0f} damage per second')
    rounds=number(gun.get('magazine_size'))
    if rounds:parts.append(f'{rounds:,g} round'+('s' if rounds!=1 else ''))
    listed=row.get('description_data');reach=next((d.get('value') for d in listed if isinstance(d,dict) and d.get('name')=='Effective Range'),None) if isinstance(listed,list) else None
    if isinstance(reach,str) and reach.strip():parts.append('range '+reach.strip()[:30])
    if isinstance(gun.get('class'),str) and gun['class']:parts.append(gun['class'][:30].lower())
    buys,_=quotes(row,'price_buy')
    if buys:
        parts.append(f'from {money(buys[0][0])} at {where(buys[0][1],buys[0][2])}')
    elif row.get('is_craftable') is True:parts.append('craftable, no shop price recorded')
    return ', '.join(parts)


def reply(kb,ask,values=None,*,spoken=False):
    rows=weapons(kb)
    if not rows:return 'I have no FPS weapon records yet. Acquire item knowledge in the Knowledge tab, then ask again.'
    kind=ask['type']
    if kind=='weapons':
        # One answer over every type would only show the railgun; give the top of each hand-held class instead.
        found=[]
        for name in ('rifles','SMGs','shotguns','LMGs','sniper rifles'):
            best=ranked(rows,name)
            if best:found.append((name,best[0]))
        if not found:return 'My FPS weapon records have no damage numbers.'
        if spoken:return 'By recorded damage: '+'; '.join(f'{name[:-1]}, {row["name"]}' for name,row in found[:3])+'. Handling and armor are not counted.'
        lines=['Top FPS weapon of each type by recorded damage:']+[f'- {name[0].upper()+name[1:-1]}: {row["name"]}: {details(row)}.' for name,row in found]
    else:
        by_shot=TYPES[kind][2];best=ranked(rows,kind);measure='damage per shot' if by_shot else 'damage per second'
        if not best:return f'I have no {kind} with damage numbers in my records.'
        if spoken:
            text=f'By {measure}, the {best[0]["name"]}: {details(best[0])}.'
            return text+(f' Next, the {best[1]["name"]}.' if len(best)>1 else '')+' Handling and armor are not counted.'
        lines=[f'Best {kind} by {measure}:']+[f'{n}. {row["name"]}: {details(row)}.' for n,row in enumerate(best[:TYPED],1)]
    version=next((row.get('version') for row in rows if row.get('version')),'unknown')
    lines.append(f'From Wiki item records (game version {version}), before armor and range falloff. Recoil, spread and time to kill are not ranked, so try them at a range.')
    return '\n'.join(lines)


def ranked(rows,kind):
    _,types,by_shot=TYPES[kind];found=[]
    for row in rows:
        name,dps,shot=figures(row);value=shot if by_shot else dps
        if name in types and value:found.append((value,row))
    return [row for _,row in sorted(found,key=lambda f:(-f[0],f[1]['name']))]


NAMED=(re.compile(r"(?:what is |how much is )?(?:the )?(?:damage|dps|stats?|fire rate|range|magazine size)(?: (?:of|for|on))(?: the| a| an)? (?P<x>[\w' -]{2,40})"),
       re.compile(r"how much (?:damage|dps) (?:does|do) (?:the |a |an )?(?P<x>[\w' -]{2,40}?) (?:do|deal|have|make)"),
       re.compile(r"(?:how (?:good|strong|powerful) is|what range does|how many (?:rounds|bullets|shots) does) (?:the |a |an )?(?P<x>[\w' -]{2,40}?)(?: (?:have|hold))?"))


def named_reply(kb,text):
    """The recorded numbers of one hand weapon ("what's the damage of the P4-AR"), or None when no single weapon is named."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160:return None
    t=re.sub(r"\b(what|how)'s\b",r'\1 is',clean(text))
    m=next((m for p in NAMED if (m:=p.fullmatch(t))),None)
    if m is None or t.startswith('/'):return None
    squash=lambda v:re.sub(r'[^0-9a-z]','',v.casefold());want=squash(m['x'])
    if len(want)<3:return None
    kind=re.compile(r'\b(?:rifle|smg|lmg|hmg|pistol|shotgun|sniper|launcher)\b',re.I)
    found=[row for row in weapons(kb) if want in (squash(row['name']),squash(kind.sub('',row['name'])))] or [row for row in weapons(kb) if squash(row['name']).startswith(want)]
    if len(found)!=1:return None
    facts=details(found[0])
    return f'{found[0]["name"]}: {facts}.\nBefore armor and range falloff.' if any(figures(found[0])[1:]) else None


# "what does the P4-AR do against heavy armor": every armor record states what its weight class takes off (armor_ask.py).
GEAR=r"(?P<w>light|medium|heavy) armou?r"
AGAINST=(re.compile(r"(?:what is |which is )?(?:the )?(?:best|strongest) (?P<x>[\w' -]{2,30}?) (?:to use )?(?:against|for|versus|vs|through) "+GEAR),
         re.compile(r"(?:how much (?:damage|dps) (?:does|do|will)|what (?:does|do|will|can)) (?:the |a |an |my )?(?P<x>[\w' -]{2,40}?) (?:do|deal|hit)(?: to| against| on| through)(?: someone in)? "+GEAR),
         re.compile(r"(?:how (?:good|strong|effective) is )?(?:the |a |an |my )?(?P<x>[\w' -]{2,40}?) (?:damage )?(?:against|versus|vs|through) "+GEAR))
NEEDS_CLASS=('light','medium','heavy')


def lets_through(kb):
    """{'light': {damage type: share that gets through}, ...}: what most saved torso armor of the newest patch states."""
    found={}
    with kb.connect() as db:
        rows=list(ready_records.rows(db,'items_Char_Armor_Torso',5000))
        newest=max((patch(r.get('version'))[:3] for r in rows),default=[])
        for row in rows:
            weight=str(row.get('sub_type') or '').casefold()
            suit=row.get('suit_armor') if isinstance(row.get('suit_armor'),dict) else {}
            stated=suit.get('damage_resistance') if isinstance(suit.get('damage_resistance'),dict) else {}
            share=tuple(sorted((k,v['multiplier']) for k,v in stated.items() if isinstance(v,dict) and type(v.get('multiplier')) in (int,float) and 0<v['multiplier']<=1))
            if weight in NEEDS_CLASS and share and patch(row.get('version'))[:3]==newest:
                counts=found.setdefault(weight,{});counts[share]=counts.get(share,0)+1
    return {weight:dict(max(counts.items(),key=lambda c:c[1])[0]) for weight,counts in found.items()}


def after_armor(row,shares):
    """(per shot, damage per second) against one weight class, or None when the record can't say it cleanly."""
    _,dps,shot=figures(row);gun=row['personal_weapon'];pellets=number(gun.get('pellets_per_shot')) or 1
    listed=gun.get('damages')
    if not shot or not isinstance(listed,list):return None
    parts=[(d.get('name'),number(d.get('damage'))) for d in listed if isinstance(d,dict)]
    whole=sum(v or 0 for _,v in parts)*pellets
    # Charged and exploding weapons record damage that does not add up to their shot figure.
    if not whole or abs(whole-shot)>shot*.02 or any(v and name not in shares for name,v in parts):return None
    left=sum(v*shares[name] for name,v in parts if v)*pellets
    return left,dps*left/whole if dps else None


def armor_reply(kb,text,*,spoken=False):
    """One hand weapon, or the best of a type, against an armor weight; None for any other question."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160:return None
    t=re.sub(r"\b(what|how)'s\b",r'\1 is',clean(text))
    m=next((m for p in AGAINST if (m:=p.fullmatch(t))),None)
    if m is None or t.startswith('/'):return None
    rows=weapons(kb);classes=lets_through(kb);weight=m['w']
    if not rows or weight not in classes:return None
    squash=lambda v:re.sub(r'[^0-9a-z]','',v.casefold());said=m['x'].strip();want=squash(said)
    group=next((name for name,pattern in WORDS if pattern.fullmatch(said)),'weapons' if said in ('gun','weapon') else None)
    lead=''
    if group:
        if group=='weapons':
            cuts=', '.join(f'{w} {(1-classes[w].get("physical",1))*100:.0f}%' for w in NEEDS_CLASS if w in classes)
            return f'Armor takes the same share off every gun, stun aside ({cuts}), so it does not change which gun is best. Ask for the best rifle, SMG, shotgun or sniper rifle.'
        best=ranked(rows,group)
        if not best:return None
        row=best[0];lead=f'{weight.capitalize()} armor takes the same share off every one of them, so the pick does not change: the {row["name"]}. '
    else:
        kind=re.compile(r'\b(?:rifle|smg|lmg|hmg|pistol|shotgun|sniper|launcher)\b',re.I)
        found=[r for r in rows if len(want)>=3 and want in (squash(r['name']),squash(kind.sub('',r['name'])))] or [r for r in rows if len(want)>=3 and squash(r['name']).startswith(want)]
        if len(found)!=1:return None
        row=found[0]
    hit=after_armor(row,classes[weight])
    if hit is None:return lead+f'My record for the {row["name"]} does not add up cleanly enough to work out what gets through armor.'
    _,dps,shot=figures(row);rounds=number(row['personal_weapon'].get('magazine_size')) or 0
    text=lead+f'Against {weight} armor the {row["name"]} does {hit[0]:,.1f} a shot instead of {shot:,g}'
    if hit[1] and rounds>1:text+=f', or {hit[1]:,.0f} damage per second instead of {dps:,.0f}'
    text+='.'
    others=[(w,after_armor(row,classes[w])) for w in NEEDS_CLASS if w!=weight and w in classes]
    if others:text+=' A shot does '+' and '.join(f'{a[0]:,.1f} against {w}' for w,a in others if a)+'.'
    return text+('' if spoken else f'\nWiki item records (game version {row.get("version") or "unknown"}), for a hit on the armor before range falloff. I have no figures for head or limb hits, so I don\'t count shots to kill.')
