"""Star Citizen snapshot outfitting and explicit firing scenarios, not game control."""
from collections import Counter
import math
from .gameplay import named, records, provenance
from .operations import assess_records, number
from .ship_advisor import value

HELP = ('/assembly-ports ship | port | parent type | parent item; '
        '/assembly-check ship | port | parent type | parent item | child port | child type | child item; '
        '/weapon-cycle weapon | seconds | rounds per full charge | recharge rounds/s | recharge delay s | hit percent; '
        '/missile-plan ship | signal (any/Infrared/Electromagnetic/CrossSection) | damage/lock')
PARENTS = {'Turret','MissileLauncher','BombLauncher','WeaponGun','QuantumDrive'}
CHILDREN = {'WeaponGun','Missile','Bomb','WeaponAttachment','QuantumDrive','Turret'}


def exact_port(rows, name):
    found = [p for p in rows if isinstance(p,dict) and isinstance(p.get('name'),str) and p['name'].casefold()==name.casefold()]
    if len(found)!=1: raise ValueError('Port not found or ambiguous within selected hierarchy.')
    return found[0]


def check(ship, port, kind, item):
    reasons, unknown = assess_records(ship,port,kind,item)
    if reasons or unknown: raise ValueError('Documented compatibility rejected or unknown: '+', '.join(reasons+unknown))


def parent_context(kb, ship_name, port_name, kind, item_name):
    if kind not in PARENTS: raise ValueError('Unsupported assembly type.')
    ship=named(kb,'ships',ship_name)
    port=exact_port(ship.get('ports') or [],port_name)
    if item_name.casefold()=="stock":
        uid=port.get("equipped_item_uuid")
        matches=[r for r in records(kb,"items_"+kind) if uid and r.get("uuid")==uid and r.get("version")==ship.get("version")]
        if len(matches)!=1:raise ValueError("Stock parent UUID unresolved or ambiguous for this version.")
        parent=matches[0]
    elif item_name.startswith("uuid:"):
        uid=item_name[5:]
        matches=[r for r in records(kb,"items_"+kind) if uid and r.get("uuid")==uid and r.get("version")==ship.get("version")]
        if len(matches)!=1:raise ValueError("Parent UUID unresolved or ambiguous for this version.")
        parent=matches[0]
    else:parent=named(kb,"items_"+kind,item_name)
    check(ship,port,kind,parent)
    children=parent.get('ports')
    if not isinstance(children,list) or not 1<=len(children)<=128 or not all(isinstance(p,dict) for p in children):
        raise ValueError('No bounded documented child-port template for selected assembly.')
    # This validates a proposed parent template, not its installed child inventory.
    return ship,parent,children


def assembly_ports(kb,*args):
    ship,parent,children=parent_context(kb,*args)
    lines=[f'{ship["name"]} / {parent["name"]}{provenance(parent)} — proposed assembly template:']
    for p in children:
        lines.append(f'  {p.get("name")}: {p.get("compatible_types")} size {p.get("sizes")}; editable={p.get("editable") is True}')
    lines.append('Template only; does not establish installed children or full assembly feasibility.')
    return '\n'.join(lines)


def assembly_check(kb,ship_name,port,kind,parent_name,child_port,child_kind,child_name):
    if child_kind not in CHILDREN:raise ValueError('Unsupported child type.')
    ship,parent,children=parent_context(kb,ship_name,port,kind,parent_name)
    slot=exact_port(children,child_port)
    child=named(kb,'items_'+child_kind,child_name)
    check(ship,slot,child_kind,child)
    return (f'{ship["name"]} / {port} / {parent["name"]} / {slot["name"]} / {child["name"]}: '
            f'passes documented parent and immediate-child checks{provenance(child)}. '
            'Candidate only; deeper descendants, installation, resource usage and actual game compatibility not verified.')


def firing_model(seconds, rpm, capacity, recharge, delay, alpha, hit):
    """Full burst, then full refill; no firing during refill. Units are shots, not energy."""
    period=60/rpm
    # Every round occupies one full shot interval. No partial shot at horizon.
    burst=capacity*period
    # Keep a finite magazine when recharge is zero. Otherwise identical complete cycles.
    if recharge==0:
        shots=min(capacity,math.floor(seconds/period+1e-9))
    else:
        cycle=burst+delay+capacity/recharge
        complete=math.floor(seconds/cycle)
        remainder=max(0,seconds-complete*cycle)
        shots=complete*capacity+min(capacity,math.floor(remainder/period+1e-9))
    return shots,shots*alpha*hit/100


def weapon_cycle(kb,name,seconds,capacity,recharge,delay,hit):
    row=named(kb,'items_WeaponGun',name)
    if not row.get('version') or row.get('type')!='WeaponGun':raise ValueError('Versioned gun record required.')
    seconds=number(seconds,0.1,3600);capacity=number(capacity,1,100000)
    if capacity!=int(capacity):raise ValueError('Enter a whole number of effective shots per charge/magazine.')
    capacity=int(capacity);recharge=number(recharge,0,1e5);delay=number(delay,0,3600);hit=number(hit,0,100)
    rpm=value(row,('vehicle_weapon','rpm'));alpha=value(row,('vehicle_weapon','damage','alpha_total'))
    if rpm is None or not 0<rpm<=100000 or alpha is None or alpha>1e9:raise ValueError('Missing/invalid recorded RPM or alpha.')
    shots,damage=firing_model(seconds,rpm,capacity,recharge,delay,alpha,hit)
    sustained=value(row,('vehicle_weapon','damage','sustained_60s'))
    return (f'{name}{provenance(row)} — manual full-burst/full-refill scenario\n'
            f'Recorded RPM {rpm:g}; alpha {alpha:g}; recorded sustained_60s {sustained if sustained is not None else "unknown"}.\n'
            f'Entered effective shots {capacity}; refill {recharge:g} shots/s; delay {delay:g}s; hit {hit:g}%.\n'
            f'Over {seconds:g}s: {shots} shots; expected nominal damage {damage:g}; modeled mean {damage/seconds:g}/s.\n'
            'No simultaneous recharge, heat, fire-mode variation, shield resistance, penetration, actual capacitor sharing or live damage modeled. Enter measured effective shot capacity/rate; zero refill means finite magazine. Not an actual combat outcome.')


def missile_plan(kb,name,signal,objective):
    if signal not in ('any','Infrared','Electromagnetic','CrossSection') or objective not in ('damage','lock'):
        raise ValueError('Choose any/Infrared/Electromagnetic/CrossSection and damage/lock.')
    ship=named(kb,'ships',name);version=ship.get('version')
    if not version:raise ValueError('Ship snapshot version required.')
    racks=records(kb,'items_MissileLauncher'); missiles=records(kb,'items_Missile')
    ids=Counter(r.get('uuid') for r in missiles if r.get('version')==version and isinstance(r.get('uuid'),str))
    names=Counter(r.get('name','').casefold() for r in missiles if isinstance(r.get('name'),str))
    # Only top-level stock racks: do not mistake embedded templates for installed racks.
    roots=[p for p in ship.get('ports') or [] if isinstance(p,dict) and p.get('type')=='MissileLauncher']
    if len(roots)>64:raise ValueError('Rack limit exceeded.')
    lines=[f'{name}{provenance(ship)} — stock rack template missile candidates ({signal}, {objective}).']
    count=0; total=0; unresolved=0; examined=0
    root_names=Counter(str(p.get('name','')).casefold() for p in ship.get('ports') or [] if isinstance(p,dict))
    for root in roots:
        uid=root.get('equipped_item_uuid'); matches=[r for r in racks if uid and r.get('uuid')==uid and r.get('version')==version and r.get('type')=='MissileLauncher']
        if not isinstance(root.get('name'),str) or len(matches)!=1 or root_names[str(root.get('name','')).casefold()]!=1:
            unresolved+=1;lines.append(f'  {root.get("name")}: unresolved stock rack');continue
        rack=matches[0]; slots=rack.get('ports'); limit=rack.get('max_missiles')
        # Reconcile recorded maximum with the exact number of missile slots, not a guessed count.
        if not isinstance(slots,list) or not all(isinstance(p,dict) for p in slots):
            unresolved+=1;lines.append(f'  {root.get("name")}: missing child template');continue
        slots=[p for p in slots if p.get('type')=='Missile']
        if type(limit) is not int or limit!=len(slots) or not 1<=limit<=64 or any(not isinstance(p.get('name'),str) for p in slots) or len({p['name'].casefold() for p in slots})!=limit:
            unresolved+=1;lines.append(f'  {root.get("name")}: inconsistent slot count or identity');continue
        examined+=limit
        if examined>256:raise ValueError('Missile slot limit exceeded.')
        for slot in slots:
            picks=[]
            for m in missiles:
                n=m.get('name');u=m.get('uuid');s=(m.get('missile') or {}).get('signal_type') if isinstance(m.get('missile'),dict) else None
                if not isinstance(n,str) or not n or names[n.casefold()]!=1 or not isinstance(u,str) or ids[u]!=1 or (signal!='any' and s!=signal):continue
                reasons,unknown=assess_records(ship,slot,'Missile',m)
                dmg=value(m,('missile','damage_total')); lock=value(m,('missile','lock_time'))
                if reasons or unknown or dmg is None or lock is None:continue
                picks.append(((-dmg,lock,n) if objective=='damage' else (lock,-dmg,n),n,dmg,lock,s))
            if not picks:
                unresolved+=1;lines.append(f'  {root["name"]}/{slot["name"]}: no documented candidate');continue
            _,n,dmg,lock,s=min(picks);count+=1;total+=dmg
            lines.append(f'  {root["name"]}/{slot["name"]}: {n} ({s}; nominal damage {dmg:g}; lock {lock:g}s)')
    lines.append(f'Candidate slots: {count}; nominal summed damage: {total:g}; unresolved racks/slots: {unresolved}.')
    lines.append('Independent choices for documented stock-rack templates only. No installed missile count, launch sequence, hit probability, availability, simultaneous lock, price or live fit inferred. Nothing applied.')
    return '\n'.join(lines)


def command(kb,verb,args):
    commands={'/assembly-ports':(assembly_ports,4),'/assembly-check':(assembly_check,7),'/weapon-cycle':(weapon_cycle,6),'/missile-plan':(missile_plan,3)}
    if verb not in commands:return None
    f,n=commands[verb]
    if len(args)!=n:raise ValueError(HELP)
    return f(kb,*args)
