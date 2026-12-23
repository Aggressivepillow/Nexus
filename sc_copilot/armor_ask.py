"""Body armor in plain words: "what's the best armor", "best heavy armor", "best helmet", "how much does medium armor stop".

Every armor record states how much damage its weight class takes off, so the class decides, not the brand (checked over all
saved cores and helmets 2026-12-23: light 20%, medium 30%, heavy 40%). The reply names the classes from the records and the
cheapest full-price core or helmet a shop is reported to sell. Read-only local records, no model.
"""
import json
import re
import sqlite3

from .item_value import LEAD,clean,money,quotes,source_line,where

BEST=r"(?:best|strongest|toughest|good|top|most protective|highest rated)"
WORDS=r"(?:(?:fps|body|personal|combat) )?(?:armou?rs?(?: sets?)?|suits? of armou?r|helmets?|(?:armou?r )?cores?|chest ?plates?|torso armou?r)"
ASK=(re.compile(rf"(?:what is |what are |which is |give me |recommend )?(?:the |a |some )?{BEST} (?P<w>light |medium |heavy )?(?P<x>{WORDS})(?: (?:to (?:buy|wear|get|use)|for (?:fps|combat|fighting|bunkers?|protection|beginners?)|i can (?:buy|get)|out there))?"),
     re.compile(rf"(?:what|which) (?P<w>light |medium |heavy )?(?P<x>{WORDS}) (?:should i (?:wear|buy|get|use)|is (?:the )?{BEST}|(?:gives|has|offers) (?:the )?(?:most|best) (?:protection|damage reduction))"),
     re.compile(rf"(?:how much|what) (?:damage |protection )?(?:does|do) (?P<w>light |medium |heavy )(?P<x>{WORDS}) (?:stop|reduce|absorb|take off|give|block|have)"),
     re.compile(rf"(?:what is the difference between|is) (?:light|medium|heavy)(?: armou?r)?(?:,| and| or| better than)(?: (?:light|medium|heavy))?(?: and (?:light|medium|heavy))? (?P<x>{WORDS})(?: better)?"))
CLASSES=('Light Armor','Medium Armor','Heavy Armor')


def parse(question):
    """{'piece': 'core'|'helmet', 'weight': 'light'|'medium'|'heavy'|None} or None. Pure."""
    t=clean(question)
    if not t or t.startswith('/') or len(t)>160:return None
    t=re.sub(r'\s+(?:please|right now)$','',LEAD.sub('',t,count=1).strip(' ,'))
    for pattern in ASK:
        if m:=pattern.fullmatch(t):
            weight=(m.groupdict().get('w') or '').strip()
            return {'piece':'helmet' if 'helmet' in m['x'] else 'core','weight':weight or None}
    return None


def armor(db,piece):
    """{class: {'cut': most common reduction in %, 'rows': [(price, name, place, system)], 'info': (patch, date)}} of the newest saved patch."""
    from .ship_pick import patch
    rows=[]
    for raw, in db.execute('SELECT body FROM records WHERE category=? LIMIT 5000',('items_Char_Armor_'+('Helmet' if piece=='helmet' else 'Torso'),)):
        try:row=json.loads(raw)
        except ValueError:continue
        if isinstance(row,dict) and isinstance(row.get('name'),str) and isinstance(row.get('description_data'),list):rows.append(row)
    newest=max((patch(r.get('version')) for r in rows),default=[]);cuts={};out={}
    for row in rows:
        if patch(row.get('version'))!=newest:continue
        listed={d.get('name'):str(d.get('value') or '') for d in row['description_data'] if isinstance(d,dict)}
        kind=listed.get('Item Type');cut=re.fullmatch(r'(\d{1,2}) ?%',listed.get('Damage Reduction',''))
        if not cut or kind not in CLASSES:continue
        cuts.setdefault(kind,[]).append(int(cut[1]));entry=out.setdefault(kind,{'rows':[],'info':None})
        buys,info=quotes(row,'price_buy')
        if buys:entry['rows'].append((buys[0][0],row['name'],int(cut[1]),buys[0][1],buys[0][2]));entry['info']=max(filter(None,(entry['info'],info)))
    for kind,entry in out.items():
        entry['cut']=max(set(cuts[kind]),key=cuts[kind].count);entry['rows']=sorted(r for r in entry['rows'] if r[2]==entry['cut'])
    return out


def reply(kb,question):
    ask=parse(question)
    if ask is None:return None
    try:
        with kb.connect() as db:found=armor(db,ask['piece'])
    except (sqlite3.Error,ValueError,TypeError,KeyError) as exc:return f'I could not read the saved armor records ({type(exc).__name__}).'
    if not found:return None
    by=sorted(found.items(),key=lambda k:-k[1]['cut'])
    label=lambda kind:kind.split()[0].lower()
    kind,entry=next((k for k in by if label(k[0])==ask['weight']),by[0]);piece='helmets' if ask['piece']=='helmet' else 'chest pieces'
    others=[f'{label(k)} {e["cut"]}%' for k,e in by if k!=kind]
    text=f'{label(kind).capitalize()} armor takes {entry["cut"]}% off the damage that hits it'+(f'; {" and ".join(others)}' if others else '')+f'. Within a class the {piece} all protect the same, so pick by looks, price and pockets.'
    if entry['rows']:
        low=entry['rows'][0];text+=f'\nThe cheapest {label(kind)} {piece[:-1]} reported in a shop is the {low[1]}, {money(low[0])} at {where(low[3],low[4])}.'
        text+='\n'+source_line(entry['info'])
    return text
