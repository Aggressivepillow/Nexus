"""Version-pinned, explicit recursive candidate configurations and manual shared capacitor scenarios."""
from .superseded import CURRENT
import hashlib
import heapq
import json
import math
from .engineering import decode, scalar
from .gameplay import category_query, named, provenance
from .operations import KINDS, label, exact_patch
from .weapon_advisor import PARENTS, CHILDREN, exact_port, check
from .ship_advisor import value

HELP = ('/configuration-check ship | JSON tree; /configuration-save name | ship | JSON tree; '
        '/configuration-show name; /configuration-export name; /configuration-list; /configuration-remove name; '
        '/shared-capacitor JSON scenario')
ALLOWED = set(KINDS) | PARENTS | CHILDREN
MAX_NODES = 128
MAX_DEPTH = 8
MAX_EVENTS = 100_000


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def parse(raw):
    try:
        return decode(raw)
    except RecursionError as exc:
        raise ValueError('JSON nesting too deep.') from exc


def name_text(v):
    if not isinstance(v, str) or v != v.strip() or '|' in v:
        raise ValueError('Expected an exact printable name without pipe separators.')
    return label(v)


def query(db, category, name=None):
    sql = 'SELECT body FROM records WHERE records MATCH ? AND category=? AND '+CURRENT
    args = [category_query(category), category]
    if name is not None:
        sql += ' AND lower(name)=lower(?)'; args.append(name)
    return [json.loads(r[0]) for r in db.execute(sql, args)]


def validate(db, ship_name, tree):
    ships = query(db, 'ships', name_text(ship_name))
    if len(ships) != 1 or not exact_patch(ships[0]):
        raise ValueError('One unambiguous versioned ship required.')
    ship = ships[0]; version = ship['version']; cache = {}; rows = []; missing = []; evidence = []
    def walk(ports, nodes, path=(), ancestors=()):
        if not isinstance(ports, list) or len(ports)>256 or not all(isinstance(p,dict) for p in ports):
            raise ValueError('Invalid or oversized documented port template.')
        if not isinstance(nodes,list) or len(nodes)>MAX_NODES or len(path)>MAX_DEPTH:
            raise ValueError('Invalid selection list or hierarchy depth exceeded.')
        seen=set()
        for n in nodes:
            if len(rows)>=MAX_NODES or len(path)>=MAX_DEPTH:
                raise ValueError('Configuration node/depth limit exceeded.')
            if not isinstance(n,dict) or set(n)!={'port','kind','item','children'}:
                raise ValueError('Each selection requires port, kind, item, children.')
            port_name,kind,selector = (name_text(n[k]) for k in ('port','kind','item'))
            key=port_name.casefold()
            if key in seen:raise ValueError('Duplicate selection in one port scope.')
            seen.add(key)
            if kind not in ALLOWED:raise ValueError('Unsupported equipment type.')
            p=exact_port(ports,port_name)
            if p.get('attached_vehicle'):raise ValueError('Attached vehicles are not editable equipment.')
            if kind not in cache:cache[kind]=query(db,'items_'+kind)
            catalog=cache[kind]
            if selector.casefold()=='stock' or selector.startswith('uuid:'):
                uid=p.get('equipped_item_uuid') if selector.casefold()=='stock' else selector[5:]
                matches=[r for r in catalog if uid and r.get('uuid')==uid and r.get('version')==version]
            else:
                matches=[r for r in catalog if isinstance(r.get('name'),str) and r['name'].casefold()==selector.casefold() and r.get('version')==version]
            if len(matches)!=1:raise ValueError('Unresolved or ambiguous component: '+selector)
            item=matches[0]; uid=item.get('uuid')
            if not isinstance(uid,str) or not uid or sum(r.get('uuid')==uid and r.get('version')==version for r in catalog)!=1:
                raise ValueError('Unambiguous component UUID required.')
            if (kind,uid) in ancestors:raise ValueError('Recursive component cycle in selected hierarchy.')
            check(ship,p,kind,item)
            current=path+(p['name'],)
            rows.append((current,kind,item.get('name',uid),uid))
            evidence.append((current,digest(p),digest(item)))
            children=item.get('ports',[])
            if children is None:children=[]
            walk(children,n['children'],current,ancestors+((kind,uid),))
        for p in ports:
            pname=p.get('name')
            if not isinstance(pname,str) or pname.casefold() not in seen:
                if len(missing)>=1024:raise ValueError('Unspecified port report limit exceeded.')
                missing.append(path+(str(pname),))
    if not isinstance(tree,list) or not tree:raise ValueError('Select at least one root port.')
    walk(ship.get('ports') or [],tree)
    return {'ship':ship['name'],'version':version,'rows':rows,'unspecified':missing,
            'fingerprint':digest([ship,evidence]),'tree':tree}


def compatible_choices(db, ship_name, ancestors, used_ports, port_name=None, kind=None):
    """Bounded candidate discovery for one immediate scope of a recursive draft.

    Ancestors are selected nodes from root to parent (children ignored); validate
    that branch first. Never mutate the draft or infer unspecified descendants.
    """
    from collections import Counter
    from .operations import assess_records
    ships=query(db,'ships',name_text(ship_name))
    if len(ships)!=1 or not exact_patch(ships[0]):
        raise ValueError('One unambiguous versioned ship required.')
    ship=ships[0]; ports=ship.get('ports') or []; lineage=set()
    if not isinstance(ancestors,list) or len(ancestors)>=MAX_DEPTH:
        raise ValueError('Ancestor depth limit reached.')
    if ancestors:
        branch=[]
        for n in reversed(ancestors):
            branch=[dict(port=n['port'],kind=n['kind'],item=n['item'],children=branch)]
        checked=validate(db,ship_name,branch)
        lineage={(k,u) for _,k,_,u in checked['rows']}
        _,pk,_,uid=checked['rows'][-1]
        matches=[r for r in query(db,'items_'+pk) if r.get('uuid')==uid and r.get('version')==ship['version']]
        if len(matches)!=1:raise ValueError('Parent template unresolved.')
        ports=matches[0].get('ports') or []
    if not isinstance(ports,list) or len(ports)>256 or not all(isinstance(p,dict) for p in ports):
        raise ValueError('Invalid or oversized port template.')
    names=Counter(p['name'].casefold() for p in ports if isinstance(p.get('name'),str))
    used={n.casefold() for n in used_ports}
    eligible=[p for p in ports if isinstance(p.get('name'),str) and names[p['name'].casefold()]==1 and p['name'].casefold() not in used and p.get('editable') is True and not p.get('attached_vehicle')]
    if port_name is None:return sorted(p['name'] for p in eligible)
    port=exact_port(eligible,port_name)
    kinds=sorted({spec['type'] for spec in (port.get('compatible_types') or []) if isinstance(spec,dict) and isinstance(spec.get('type'),str) and spec['type'] in ALLOWED})
    if kind is None:return kinds
    if kind not in kinds:raise ValueError('Unsupported type for this port.')
    catalog=query(db,'items_'+kind)
    if len(catalog)>20000:raise ValueError('Catalog too large for interactive discovery.')
    ids=Counter(r['uuid'] for r in catalog if r.get('version')==ship['version'] and isinstance(r.get('uuid'),str) and r['uuid'])
    choices=[]
    for item in catalog:
        uid=item.get('uuid'); name=item.get('name')
        if not isinstance(uid,str) or not isinstance(name,str) or ids[uid]!=1 or (kind,uid) in lineage or item.get('version')!=ship['version']:continue
        try:name_text('uuid:'+uid)
        except ValueError:continue
        reasons,unknown=assess_records(ship,port,kind,item)
        if reasons or unknown:continue
        choices.append((name,'uuid:'+uid,uid==port.get('equipped_item_uuid')))
    if len(choices)>250:raise ValueError('More than 250 compatible candidates; enter an exact UUID manually.')
    return sorted(choices,key=lambda r:(not r[2],r[0].casefold(),r[1]))


def describe(result):
    lines=[f'{result["ship"]} [snapshot {result["version"]}] — {len(result["rows"])} explicitly checked selections.']
    lines.extend(' / '.join(path)+f': {item} ({kind}; {uid})' for path,kind,item,uid in result['rows'])
    lines.append(f'Unspecified ports: {len(result["unspecified"])} (not validated or presumed empty).')
    lines.extend('  '+ ' / '.join(path) for path in result['unspecified'][:50])
    if len(result['unspecified'])>50:lines.append('  Additional unspecified paths omitted.')
    lines.append('Recursive candidate checks only; no actual installed loadout, resource feasibility or game fit established.')
    return '\n'.join(lines)


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS recursive_configurations (name TEXT PRIMARY KEY COLLATE NOCASE, ship TEXT NOT NULL, version TEXT NOT NULL, fingerprint TEXT NOT NULL, body TEXT NOT NULL)')


def capacitor(kb, obj):
    """Deterministic scheduled firing opportunities, one shared energy pool, explicit priority order."""
    if not isinstance(obj,dict) or set(obj)!={'seconds','capacity','initial','recharge','delay','weapons'}:
        raise ValueError('Expected seconds, capacity, initial, recharge, delay and weapons.')
    duration,cap,energy,rate,delay=(scalar(obj[k]) for k in ('seconds','capacity','initial','recharge','delay'))
    if not 0.1<=duration<=3600 or cap<=0 or energy>cap or delay>3600:
        raise ValueError('Duration 0.1–3600s, positive capacity, initial <= capacity, delay <=3600s.')
    groups=obj['weapons']
    if not isinstance(groups,list) or not 1<=len(groups)<=16:raise ValueError('Enter 1–16 weapon groups in priority order.')
    specs=[]; versions=set(); seen=set(); events=0
    for g in groups:
        if not isinstance(g,dict) or set(g)!={'name','weapon','count','energy_per_shot','hit'}:
            raise ValueError('Each group requires name, weapon, count, energy_per_shot, hit.')
        name=name_text(g['name']); weapon=name_text(g['weapon'])
        if name.casefold() in seen:raise ValueError('Duplicate group name.')
        seen.add(name.casefold())
        count=scalar(g['count'],32); cost=scalar(g['energy_per_shot']); hit=scalar(g['hit'],100)
        if count<1 or count!=int(count) or cost<=0:raise ValueError('Positive energy per shot and whole count 1–32 required.')
        row=named(kb,'items_WeaponGun',weapon)
        rpm=value(row,('vehicle_weapon','rpm'));alpha=value(row,('vehicle_weapon','damage','alpha_total'))
        if row.get('type')!='WeaponGun' or not exact_patch(row) or rpm is None or not 0<rpm<=100000 or alpha is None or alpha>1e9:
            raise ValueError('Missing versioned weapon RPM/alpha.')
        versions.add(row['version']); period=60/rpm; attempts=math.floor(duration/period+1e-9)
        events+=attempts*int(count)
        if events>MAX_EVENTS:raise ValueError('Firing opportunity limit exceeded; shorten duration or reduce groups.')
        specs.append((name,weapon,int(count),cost,hit,period,alpha,attempts))
    if len(versions)!=1:raise ValueError('Mixed weapon snapshot versions.')
    heap=[(s[5],i,1) for i,s in enumerate(specs) if s[7]];heapq.heapify(heap)
    shots=[0]*len(specs);blocked=[0]*len(specs);last_t=0;last_fire=-math.inf
    while heap:
        t,i,n=heapq.heappop(heap);s=specs[i]
        energy=min(cap,energy+rate*max(0,t-max(last_t,last_fire+delay)));last_t=t
        # Stable group priority and individual shots; no partial-energy shots.
        for _ in range(s[2]):
            if energy>=s[3] or math.isclose(energy,s[3],rel_tol=1e-12,abs_tol=0.0):
                energy=max(0.0,energy-s[3]);shots[i]+=1;last_fire=t
            else:blocked[i]+=1
        if n<s[7]:heapq.heappush(heap,((n+1)*s[5],i,n+1))
    energy=min(cap,energy+rate*max(0,duration-max(last_t,last_fire+delay)))
    damage=[n*s[6]*s[4]/100 for n,s in zip(shots,specs)]
    lines=[f'Manual shared capacitor scenario [snapshot {next(iter(versions))}]; {duration:g}s.']
    for s,n,b,d in zip(specs,shots,blocked,damage):lines.append(f'  {s[0]} ({s[2]} × {s[1]}): {n} shots, {b} energy-blocked opportunities; expected nominal damage {d:g}.')
    lines.append(f'Total expected nominal damage {sum(damage):g}; mean {sum(damage)/duration:g}/s; final pool {energy:g}/{cap:g}.')
    lines.append('Entered arbitrary consistent energy units. Recharge begins after delay since last shot; opportunities occur at RPM intervals, ties use entered priority. No actual shared capacitor physics, ballistic ammo, heat, armor or live outcome modeled.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb=='/shared-capacitor':
        if len(args)!=1:raise ValueError(HELP)
        return capacitor(kb,parse(args[0]))
    if verb not in ('/configuration-check','/configuration-save','/configuration-show','/configuration-export','/configuration-list','/configuration-remove'):return None
    with kb.connect() as db:
        tables(db)
        if verb in ('/configuration-check','/configuration-save') and len(args)==(2 if verb=='/configuration-check' else 3):
            db.execute('BEGIN IMMEDIATE' if verb=='/configuration-save' else 'BEGIN')
            ship,raw=args[-2:];tree=parse(raw);result=validate(db,ship,tree)
            if verb=='/configuration-save':
                name=name_text(args[0]);exists=db.execute('SELECT 1 FROM recursive_configurations WHERE name=?',(name,)).fetchone()
                if exists:raise ValueError('Name already exists; remove explicitly or choose a new name.')
                if db.execute('SELECT count(*) FROM recursive_configurations').fetchone()[0]>=100:raise ValueError('Configuration limit reached.')
                body=canonical(tree)
                if len(body)>32768:raise ValueError('Canonical manifest exceeds 32 KiB.')
                db.execute('INSERT INTO recursive_configurations VALUES (?,?,?,?,?)',(name,result['ship'],result['version'],result['fingerprint'],body))
                return f'Saved configuration {name}.\n'+describe(result)
            return describe(result)
        if verb=='/configuration-list' and not args:
            return '\n'.join(f'{n}: {s} [{v}]' for n,s,v in db.execute('SELECT name,ship,version FROM recursive_configurations ORDER BY name')) or 'No saved recursive configurations.'
        if verb=='/configuration-remove' and len(args)==1:
            return 'Removed configuration.' if db.execute('DELETE FROM recursive_configurations WHERE name=?',(name_text(args[0]),)).rowcount else 'Configuration not found.'
        if verb in ('/configuration-show','/configuration-export') and len(args)==1:
            db.execute('BEGIN'); row=db.execute('SELECT ship,version,fingerprint,body FROM recursive_configurations WHERE name=?',(name_text(args[0]),)).fetchone()
            if not row:raise ValueError('Configuration not found.')
            if verb=='/configuration-export':return canonical({'ship':row[0],'version':row[1],'fingerprint':row[2],'tree':parse(row[3])})
            result=validate(db,row[0],parse(row[3]))
            if result['version']!=row[1] or result['fingerprint']!=row[2]:raise ValueError('Saved configuration source changed; recheck exported tree and save a new configuration.')
            return describe(result)
    raise ValueError(HELP)
