"""Snapshot-backed Star Citizen weapon comparison, not live combat prediction."""
import json
from .engineering import decode
from .condition_planner import number,name
from .gameplay import at,numeric
from .weapon_advisor import firing_model


def lookup(db,version,identity):
    if identity.startswith('uuid:'):
        uid=identity[5:]
        if not uid:raise ValueError('Empty weapon UUID.')
        rows=db.execute("SELECT name,body FROM records WHERE category='items_WeaponGun' AND version=? AND json_extract(body,'$.uuid')=? LIMIT 2",(version,uid)).fetchall()
    else:
        rows=db.execute("SELECT name,body FROM records WHERE category='items_WeaponGun' AND version=? AND lower(name)=lower(?) LIMIT 2",(version,identity)).fetchall()
    if len(rows)!=1:raise ValueError('Weapon absent or ambiguous in exact requested patch; use unique UUID.')
    n,body=rows[0];row=json.loads(body)
    if row.get('version',row.get('game_version'))!=version or row.get('type')!='WeaponGun':
        raise ValueError('Weapon body version/type does not match selected record.')
    return n,row


def compare(kb,obj):
    if not isinstance(obj,dict) or set(obj)!={'version','seconds','weapons'}:raise ValueError('Expected version, seconds and weapons.')
    version=name(obj['version'])
    if version.casefold() in ('unknown','any'):raise ValueError('Exact recorded patch required.')
    seconds=number(obj['seconds'],0.1,3600)
    items=obj['weapons']
    if not isinstance(items,list) or not 1<=len(items)<=12:raise ValueError('Enter 1–12 weapon scenarios.')
    result=[];seen=set()
    with kb.connect() as db:
        db.execute('BEGIN')
        for item in items:
            if not isinstance(item,dict) or set(item)!={'weapon','label','capacity','refill','delay','hit','damage_factor'}:
                raise ValueError('Each scenario requires weapon, label, capacity, refill, delay, hit and damage_factor.')
            identity=name(item['weapon']);title=name(item['label'])
            if title.casefold() in seen:raise ValueError('Duplicate scenario label.')
            seen.add(title.casefold())
            capacity=item['capacity']
            if type(capacity) is not int or not 1<=capacity<=100000:raise ValueError('Capacity must be whole effective shots (1–100000).')
            refill=number(item['refill'],0,1e5);delay=number(item['delay'],0,3600)
            if 0<refill<0.000001:raise ValueError('Refill rate must be zero or at least 0.000001 shots/s.')
            hit=number(item['hit'],0,100);factor=number(item['damage_factor'],0,1)
            weapon,row=lookup(db,version,identity)
            rpm=at(row,'vehicle_weapon','rpm');alpha=at(row,'vehicle_weapon','damage','alpha_total')
            if not numeric(rpm) or not 0.001<=rpm<=100000 or not numeric(alpha) or not 0<=alpha<=1e9:
                raise ValueError('Missing or invalid recorded RPM/alpha.')
            shots,nominal=firing_model(seconds,rpm,capacity,refill,delay,alpha,hit)
            result.append({'label':title,'weapon':weapon,'rpm':rpm,'alpha':alpha,'shots':shots,
                           'nominal':nominal,'adjusted':nominal*factor,'mean':nominal*factor/seconds})
    return sorted(result,key=lambda r:(-r['adjusted'],r['label'].casefold()))


def render(kb,obj):
    rows=compare(kb,obj)
    lines=[f"Exact snapshot {obj['version']} | {obj['seconds']:g}s comparison. Entered effective shot capacity, refill, hit rate and damage factor; full burst then full refill."]
    for r in rows:
        lines.append(f"{r['label']} ({r['weapon']}): {r['rpm']:g} RPM, alpha {r['alpha']:g}, {r['shots']} shots, nominal {r['nominal']:g}, adjusted {r['adjusted']:g}, mean {r['mean']:g}/s.")
    lines.append('Ranked by modeled adjusted damage, not actual combat effectiveness. No live armor, penetration, capacitor sharing, projectile travel, heat, target maneuvering or current availability modeled.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb!='/weapon-compare':return None
    if len(args)!=1:raise ValueError('Use /weapon-compare JSON scenario.')
    return render(kb,decode(args[0]))
