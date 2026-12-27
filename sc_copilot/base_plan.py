"""Base building: what is and isn't in the game, and a material planner for a base or any big build (owner request 2026-12-21).

Players can't build bases as of Alpha 5.0 (December 2026), and CIG has published no costs. So nothing here invents
recipes: STATUS says what CIG has described, and the planner tracks materials the player enters, or the ingredients of a
real crafting blueprint, against what they have, with trips for their cargo space and prices from saved UEX reports.
"""
from .superseded import CURRENT
import json
import math
import re

from .player_tools import label

HELP='/base-add name | place or note; /base-need name | material | SCU; /base-blueprint name | crafted item | how many; /base-stock name | material | SCU you have (+10 adds); /base name | cargo SCU; /bases; /base-remove name'
CHECKED='December 21, 2026 (Alpha 5.0)'
STATUS=("Base building isn't in the game yet. As of "+CHECKED+", CIG lists it as an upcoming feature with no release date I can confirm.")
ANNOUNCED=(
    'Building starts from a construction vehicle or hub; drones gather supplied materials and build in real time, from hours to weeks by size.',
    'Structures shown so far: homes, warehouses, silos, power plants, refineries, extractors, fabricators, hangars, freight elevators, walls, turrets and shields, upgradeable from tier 1 to 3.',
    'Bases need power, upkeep and suitable terrain. High security land means a claim, taxes and full protection; lawless land means none of those.',
    'Shop terminals linked to your storage are planned, so other players can buy while you are offline.')
MAX_PROJECTS=50;MAX_MATERIALS=200
ASK=re.compile(r"\b(?:base[- ]?building|build(?:ing)? (?:a|my|our|your own|player|an org) (?:\w+ )?(?:base|outpost|homestead|settlement)|player (?:bases?|outposts?|homesteads?)|land claims?)\b",re.I)
WANT=re.compile(r"\b(?:when|can|is|are|how|what|does|do|will|tell me|status|yet)\b",re.I)
MINE=re.compile(r"\b(?:what|how much|which)\b.{0,40}\b(?:still )?(?:need|missing|left|short)\b.{0,40}\b(?:for|on) (?:my|our|the) (?P<name>[\w' -]{2,60}?)(?: project| build)?\W*$",re.I)


def parse(text):
    """('status',None) for a base building question, ('need',name) for "what do I still need for my outpost", else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160 or text.strip().startswith('/'):return None
    t=text.replace('\u2019',"'");match=MINE.search(t)
    if match and re.search(r'\b(?:base|outpost|homestead|settlement|project|hangar)\b',t,re.I):return 'need',match['name'].strip()
    return ('status',None) if ASK.search(t) and WANT.search(t) else None


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS base_projects (name TEXT PRIMARY KEY COLLATE NOCASE, note TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS base_materials (project TEXT NOT NULL COLLATE NOCASE, material TEXT NOT NULL COLLATE NOCASE, unit TEXT NOT NULL, need REAL NOT NULL, have REAL NOT NULL DEFAULT 0, PRIMARY KEY(project,material,unit))')


def quantity(text,low=0.0):
    try:value=float(str(text).strip().replace(',',''))
    except ValueError as exc:raise ValueError('Quantities must be numbers, for example 120 or 0.5.') from exc
    if not math.isfinite(value) or not low<=value<=1e9:raise ValueError('That quantity is out of range.')
    return value


def project(db,name):
    row=db.execute('SELECT name,note FROM base_projects WHERE name=?',(label(name),)).fetchone()
    if row is None:raise ValueError('No project with that name. See /bases, or create it with /base-add name | place.')
    return row


def buy_prices(db,names):
    """{material casefolded: (lowest reported buy price per SCU, terminal)} from the saved UEX reports."""
    from .item_value import commodity_rows,place,positive,where
    wanted={n.casefold() for n in names};out={}
    for name,(_,body) in commodity_rows(db).items():
        if name.casefold() not in wanted:continue
        try:rows=json.loads(body)
        except ValueError:continue
        offers=[(r['price_buy'],where(*place(r))) for r in rows if isinstance(r,dict) and positive(r.get('price_buy'))] if isinstance(rows,list) else []
        if offers:out[name.casefold()]=min(offers)
    return out


def show(db,name,cargo=None):
    name,note=project(db,name);rows=db.execute('SELECT material,unit,need,have FROM base_materials WHERE project=? ORDER BY material LIMIT ?',(name,MAX_MATERIALS)).fetchall()
    lines=[name+(f' ({note})' if note else '')]
    if not rows:return '\n'.join(lines+[f'No materials yet. Add one: /base-need {name} | material | SCU'])
    short=[(m,u,max(0,need-have)) for m,u,need,have in rows];prices=buy_prices(db,[m for m,u,left in short if u=='SCU' and left]);cost=0;unpriced=[]
    for (m,u,need,have),(_,_,left) in zip(rows,short):
        line=f'  {m}: {have:g} of {need:g} {u}'+(f', {left:g} to go' if left else ', done')
        if left and u=='SCU':
            offer=prices.get(m.casefold())
            if offer:cost+=offer[0]*left;line+=f'; about {offer[0]*left:,.0f} aUEC at {offer[1]}'
            else:unpriced.append(m)
        lines.append(line)
    haul=sum(left for _,u,left in short if u=='SCU')
    if not any(left for _,_,left in short):return '\n'.join(lines+['You have everything on the list.'])
    if haul:lines.append(f'Still to haul: {haul:g} SCU'+(f', {math.ceil(haul/cargo)} trip{"s" if math.ceil(haul/cargo)!=1 else ""} with {cargo:g} SCU of cargo' if cargo else f'. Add your cargo space for the trips: /base {name} | 96')+'.')
    if cost:lines.append(f'Buying the priced materials costs about {cost:,.0f} aUEC at the lowest saved UEX price'+(f'; no saved price for {", ".join(unpriced[:6])}' if unpriced else '')+'. Stock and prices change, so check before you fly.')
    return '\n'.join(lines)


def need(db,name,material,unit,amount,*,add=False):
    count=db.execute('SELECT count(*) FROM base_materials WHERE project=?',(name,)).fetchone()[0]
    if count>=MAX_MATERIALS:raise ValueError(f'{MAX_MATERIALS} materials per project is the limit.')
    db.execute('INSERT INTO base_materials(project,material,unit,need) VALUES (?,?,?,?) ON CONFLICT(project,material,unit) DO UPDATE SET need='+('need+' if add else '')+'excluded.need',(name,label(material),unit,amount))


def ingredients(kb,item):
    """(blueprint name, version, [(material, unit, quantity)]) for one crafted item, newest stored version."""
    from .item_value import find_name,like_terms
    where,params=like_terms(item)
    if not where:raise ValueError('Name the crafted item.')
    with kb.connect() as db:rows=db.execute(f"SELECT name,body FROM records WHERE category='blueprints_index' AND {where} AND {CURRENT} ORDER BY rowid DESC LIMIT 500",params).fetchall()
    newest={}
    for name,body in rows:newest.setdefault(name,body)
    best,_=find_name(newest,item)
    if not best:raise ValueError('No saved crafting blueprint has that name.')
    if len(best)>1:raise ValueError('Which one? '+', '.join(best[:5]))
    record=json.loads(newest[best[0]]);out=[]
    for part in record.get('ingredients') or ():
        name=part.get('name') if isinstance(part,dict) else None
        scu,units=(part.get('quantity_scu'),part.get('quantity')) if isinstance(part,dict) else (None,None);good=lambda v:type(v) in (int,float) and math.isfinite(v) and 0<v<=1e6
        if not isinstance(name,str) or not name.strip() or not (good(scu) or good(units)):raise ValueError('That blueprint has an ingredient without a quantity, so I can\'t total it.')
        out.append((name.strip()[:120],'SCU',scu) if good(scu) else (name.strip()[:120],'units',units))
    if not out:raise ValueError('That blueprint lists no ingredients.')
    return best[0],record.get('requested_version') or record.get('version') or 'unknown version',out


def reply(kb,ask,values=None,*,spoken=False):
    kind,name=ask
    if kind=='status':
        if spoken:return STATUS+' You can already collect materials for one with a base project in Nexus.'
        return '\n'.join([STATUS,'What CIG has described so far, all subject to change:']+['  '+a for a in ANNOUNCED]+['Source: the community wiki\'s summary of CIG\'s presentations. No build costs have been published, so I have none.',
                         'You can stockpile now: /base-add My outpost | Hurston, then /base-need My outpost | Steel | 200.'])
    with kb.connect() as db:
        tables(db);names=[n for n, in db.execute('SELECT name FROM base_projects ORDER BY name LIMIT ?',(MAX_PROJECTS,))]
        found=[n for n in names if n.casefold()==name.casefold()] or [n for n in names if name.casefold() in n.casefold() or n.casefold() in name.casefold()]
        if len(found)!=1:return 'Which project? '+', '.join(names[:6]) if names else 'You have no base project yet.'+('' if spoken else ' Add one with /base-add name | place.')
        if not spoken:return show(db,found[0])
        left=[(m,u,n-h) for m,u,n,h in db.execute('SELECT material,unit,need,have FROM base_materials WHERE project=? AND need>have ORDER BY need-have DESC',(found[0],))]
    return f"{found[0]} still needs "+', '.join(f'{q:g} {u} of {m}' for m,u,q in left[:4])+(f' and {len(left)-4} more' if len(left)>4 else '')+'.' if left else f'You have everything on the list for {found[0]}.'


def command(kb,verb,args):
    if verb not in ('/base-add','/base-need','/base-blueprint','/base-stock','/base','/bases','/base-remove'):return None
    args=[] if args==[''] else args;counts={'/base-add':(1,2),'/base-need':(3,),'/base-blueprint':(2,3),'/base-stock':(3,),'/base':(1,2),'/bases':(0,),'/base-remove':(1,)}
    if len(args) not in counts[verb]:raise ValueError('Use '+next(p for p in HELP.split('; ') if p.split()[0]==verb)+'.')
    recipe=ingredients(kb,args[1]) if verb=='/base-blueprint' else None
    with kb.connect() as db:
        tables(db)
        if verb=='/bases':
            rows=db.execute('SELECT p.name,p.note,count(m.material),coalesce(sum(m.have>=m.need),0) FROM base_projects p LEFT JOIN base_materials m ON m.project=p.name GROUP BY p.name ORDER BY p.name LIMIT ?',(MAX_PROJECTS,)).fetchall()
            return '\n'.join(['Base projects:']+[f'  {n}'+(f' ({t})' if t else '')+f': {done} of {c} materials ready' for n,t,c,done in rows]) if rows else 'No base projects yet. Add one: /base-add My outpost | Hurston'
        if verb=='/base-add':
            name=label(args[0]);note=label(args[1]) if len(args)==2 and args[1].strip() else ''
            if db.execute('SELECT count(*) FROM base_projects WHERE name<>?',(name,)).fetchone()[0]>=MAX_PROJECTS:raise ValueError(f'{MAX_PROJECTS} projects is the limit.')
            db.execute('INSERT INTO base_projects VALUES (?,?) ON CONFLICT(name) DO UPDATE SET note=excluded.note',(name,note));return show(db,name)
        name,_=project(db,args[0])
        if verb=='/base':
            cargo=quantity(args[1],0.001) if len(args)==2 else None;return show(db,name,cargo)
        if verb=='/base-remove':
            db.execute('DELETE FROM base_materials WHERE project=?',(name,));db.execute('DELETE FROM base_projects WHERE name=?',(name,));return f'Removed {name} and its material list.'
        if verb=='/base-need':
            amount=quantity(args[2])
            if amount:need(db,name,args[1],'SCU',amount)
            else:db.execute("DELETE FROM base_materials WHERE project=? AND material=?",(name,label(args[1])))
        elif verb=='/base-blueprint':
            batches=quantity(args[2],1) if len(args)==3 else 1
            if batches!=int(batches) or batches>1000:raise ValueError('Craft 1 to 1000.')
            for material,unit,each in recipe[2]:need(db,name,material,unit,round(each*batches,4),add=True)
            return f'Added the ingredients for {int(batches)} {recipe[0]} (blueprint from {recipe[1]}; quality needs are not checked).\n'+show(db,name)
        else:
            raw=args[2].strip();rows=db.execute('SELECT unit,have FROM base_materials WHERE project=? AND material=?',(name,label(args[1]))).fetchall()
            if len(rows)!=1:raise ValueError('That material isn\'t on this project\'s list. Add it with /base-need first.' if not rows else 'That material is listed in SCU and in units; remove one first.')
            value=max(0,rows[0][1]+(-1 if raw[0]=='-' else 1)*quantity(raw[1:])) if raw[:1] in ('+','-') else quantity(raw)
            db.execute('UPDATE base_materials SET have=? WHERE project=? AND material=?',(value,name,label(args[1])))
        return show(db,name)
