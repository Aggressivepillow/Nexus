"""Conservative snapshot planning, never a claim of validated game behavior."""
from .gameplay import at, named, numeric, provenance, records, ship_summary


def ports(ship):
    def walk(children):
        for p in children or []:
            if isinstance(p,dict):
                yield p
                yield from walk(p.get('ports'))
    return walk(ship.get('ports'))


def fit_candidates(kb, name, profile='combat'):
    ship=named(kb,'ships',name)
    if profile not in ('combat','sustain','stealth'):
        raise ValueError('Choose combat, sustain or stealth.')
    metric={'WeaponGun':('vehicle_weapon','damage','burst'), 'Shield':('shield','max_health'), 'Cooler':('cooler','coolant_segment_generation'), 'PowerPlant':('power_plant','power_segment_generation'), 'QuantumDrive':('quantum_drive','standard_jump','drive_speed')}
    if profile=='sustain':
        metric.update(WeaponGun=('vehicle_weapon','damage','sustained_60s'),Shield=('shield','regen_rate'))
    lines=[ship_summary(ship),f'Snapshot candidate ranking ({profile}); type, declared subtype and size checked. Tags must be empty or explicitly matched. Not a validated complete loadout.']
    cache={}
    for port in ports(ship):
        if port.get('editable') is not True:continue
        lo,hi=at(port,'sizes','min'),at(port,'sizes','max')
        if not numeric(lo) or not numeric(hi):continue
        types=port.get('compatible_types') or []
        if not types:continue
        for spec in types:
            if not isinstance(spec,dict) or spec.get('type') not in metric:continue
            kind=spec['type']; subtypes=spec.get('sub_types') or []
            if kind not in cache:cache[kind]=records(kb,'items_'+kind)
            tags=port.get('port_tags') or []
            required_port=port.get('required_tags') or []
            if not isinstance(tags,list) or not all(isinstance(t,str) for t in tags) or required_port:
                continue
            path=metric[kind] if profile!='stealth' else ('emission','em_idle')
            candidates=[]
            for item in cache[kind]:
                size=item.get('size');required=item.get('required_tags')
                if not numeric(size) or not lo<=size<=hi or item.get('type')!=kind:continue
                if subtypes and item.get('sub_type') not in subtypes:continue
                if item.get('version')!=ship.get('version') or not ship.get('version'):continue
                if not isinstance(required,list) or not all(isinstance(t,str) for t in required) or not set(required)<=set(tags):continue
                value=at(item,*path)
                if numeric(value):candidates.append((value,item))
            candidates.sort(key=lambda x:(x[0] if profile=='stealth' else -x[0],x[1]['name']))
            lines.append(f"{port.get('name')}: {kind} S{lo}–S{hi} ({'.'.join(path)})")
            if not candidates:lines.append('  No sufficiently documented candidates.')
            else:
                seen=set()
                for v,r in candidates:
                    key=(r['name'],v)
                    if key in seen:continue
                    seen.add(key);lines.append(f"  {r['name']}: {v}{provenance(r)}")
                    if len(seen)==3:break
    lines.append('Verify power budget, cooling, tags, stock and fit in game. Stealth ranks by reported EM idle only; missing values are not treated as zero.')
    return '\n'.join(lines)


def combat(kb, attacker, target):
    a,b=named(kb,'ships',attacker),named(kb,'ships',target)
    dps=at(a,'weaponry','pilot_sustained_dps');hp=b.get('shield_hp')
    lines=[ship_summary(a),ship_summary(b)]
    if a.get('version')!=b.get('version') or not a.get('version') or not numeric(dps) or dps<=0 or not numeric(hp) or hp<0:
        lines.append('Cannot estimate with missing, invalid or mismatched snapshot statistics.')
    else:
        lines.append(f'Idealized shield-pool arithmetic: {hp/dps:.2f} seconds at constant reported sustained pilot DPS. NOT actual shield-break time or time-to-kill.')
    lines.append('Excludes shield faces, damage absorption/penetration, regeneration, armor, range, misses, heat, ammo and pilot behavior. Advice only; no game inputs.')
    return '\n'.join(lines)


def efficiency(kb, keyword):
    if not keyword.strip():raise ValueError('Enter a mission keyword.')
    matches=[]
    for r in records(kb,'missions'):
        if r.get('released') is not True or r.get('illegal') is not False or r.get('work_in_progress') is True or r.get('not_for_release') is True:continue
        if keyword.lower() not in ' '.join(str(r.get(k) or '') for k in ('name','title','description','debug_name')).lower():continue
        pay,mins=r.get('reward_min'),r.get('time_to_complete_minutes')
        if not numeric(pay) or pay<0 or not numeric(mins) or mins<=0 or r.get('reward_currency')!='UEC':continue
        matches.append((pay*60/mins,r))
    matches.sort(key=lambda x:-x[0])
    lines=['Snapshot mission reward-rate estimates (minimum reward / recorded duration). Not live availability or actual earnings.']
    for rate,r in matches[:10]:
        lines.append(f"{r.get('title') or r.get('name')}: {rate:,.0f} UEC/h theoretical; {r['time_to_complete_minutes']} min; chain={r.get('has_chain')}; prereqs={r.get('has_prerequisites')}{provenance(r)}")
    if not matches:lines.append('No matching missions with valid duration and UEC reward.')
    lines.append('Travel, downtime, reputation, equipment and completion risk excluded. Chain flags do not establish prerequisite order.')
    return '\n'.join(lines)
