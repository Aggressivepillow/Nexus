"""Knowledge-base ship facts used with telemetry and the hangar: class-name lookup, live shield/hull HP, pledge prices.

Ship records come from the Star Citizen Wiki API (/api/vehicles), which carries class_name (the same internal name
the official telemetry reports, e.g. AEGS_Gladius), msrp and warbond_price in USD, shield_hp and health.
"""
from .superseded import CURRENT
import json
import math
import re

HELP='/ccu-value from ship | to ship; /ccu-hangar target ship'
CLASS=re.compile(r'[A-Za-z0-9_./-]{1,100}\Z')

def number(value):
    return value if type(value) in (int,float) and math.isfinite(value) and value>=0 else None

def ships(kb,names=None):
    """Every ship record, or only those with one of the given exact names; not the ones a loaded stats file replaced."""
    from .gameplay import current
    yield from current(_ships(kb,names))

def _ships(kb,names):
    names=None if names is None else list(names)[:50]
    from .ready_records import entries,loaded
    with kb.connect() as db:
        if names is None or loaded(db):
            for _,name,_,row in entries(db,'ships'):
                if (names is None or name in names) and isinstance(row.get('name'),str):yield row
            return
        for (body,) in db.execute("SELECT body FROM records WHERE category='ships' AND name IN ("+','.join('?'*len(names))+') AND '+CURRENT,names):
            try:row=json.loads(body)
            except ValueError:continue
            if isinstance(row,dict) and isinstance(row.get('name'),str):yield row

def standard(rows):
    """The ordinary ship among records that share one display name: the Wiki lists showroom, Best in Show and event copies
    of the Cutlass Black, Carrack, Polaris and others under the same name, and their class names extend the ordinary
    one (DRAK_Cutlass_Black, DRAK_Cutlass_Black_BIS2950). None when there is no such record or the versions differ."""
    names=[row.get('class_name') for row in rows]
    if (len({row.get('version') for row in rows})!=1 and not any(row.get('stats_file') for row in rows)) or not all(isinstance(n,str) and n for n in names):return None
    base=min(names,key=len);folded=[n.casefold() for n in names]
    if folded.count(base.casefold())!=1 or not all(n==base.casefold() or n.startswith(base.casefold()+'_') for n in folded):return None
    return rows[names.index(base)]

def by_class(kb,class_name):
    """The ship record whose class_name matches the telemetry class, ignoring display and showroom variants."""
    if not isinstance(class_name,str) or not CLASS.match(class_name):return None
    want=class_name.casefold();loose=None
    for row in ships(kb):
        name=row.get('class_name')
        if not isinstance(name,str):continue
        if name.casefold()==want:return row
        if loose is None and re.sub(r'_(display|showroom|template)$','',name,flags=re.I).casefold()==want:loose=row
    return loose

def live_line(kb,values):
    """One line with the knowledge-base ship name and estimated remaining shield and hull HP, or None."""
    row=by_class(kb,values.get('ship_class'))
    if row is None:return None
    parts=[row['name']]
    from .ship_pick import hull_of      # a loaded stats file has no hull health: the older figure is used
    for key,label,total in (('shield_pct','shields',number(row.get('shield_hp'))),('hull_pct','hull',hull_of(row)[0])):
        pct=values.get(key)
        if total and type(pct) in (int,float) and math.isfinite(pct) and 0<=pct<=100:
            parts.append(f'{label} about {total*pct/100:,.0f} of {total:,.0f} HP')
    return 'Ship: '+', '.join(parts)+' (knowledge-base totals times live percentages; estimates).'

def price(kb,name):
    from .gameplay import named
    row=named(kb,'ships',name)
    return row['name'],number(row.get('msrp')),number(row.get('warbond_price'))

def ccu_value(kb,source,target):
    a,a_msrp,_=price(kb,source);b,b_msrp,b_warbond=price(kb,target)
    if a_msrp is None or b_msrp is None:return f'No pledge price in the knowledge base for {a if a_msrp is None else b}; refresh ship knowledge or check RSI.'
    if b_msrp<=a_msrp:return f'{b} (${b_msrp:,.2f}) is not worth more than {a} (${a_msrp:,.2f}); a ship upgrade must go to a more valuable ship.'
    lines=[f'Standard CCU {a} → {b}: ${b_msrp-a_msrp:,.2f} (pledge prices ${a_msrp:,.2f} → ${b_msrp:,.2f}, from the knowledge base).']
    if b_warbond is not None and b_warbond<b_msrp:lines.append(f'A warbond CCU to {b} was listed at ${b_warbond-a_msrp:,.2f} when the record was made; only bought with new money.')
    lines.append('Prices change with sales and taxes. The upgrade keeps the original pledge\'s insurance. Check the price on RSI before buying.')
    return '\n'.join(lines)

def ccu_hangar(kb,target):
    """Cheapest standard CCUs from each ship you imported to the target, with the pledge's LTI flag."""
    b,b_msrp,_=price(kb,target)
    if b_msrp is None:return f'No pledge price in the knowledge base for {b}.'
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hangar_pledge_items'").fetchone():
            return 'No imported pledges yet. Import a HangarXPLOR shiplist.json under Operations first.'
        items=db.execute('SELECT ship,pledge_name,lti FROM hangar_pledge_items ORDER BY pledge_id,ordinal').fetchall()
    options=[];unknown=set()
    for ship,pledge,lti in items:
        try:name,msrp,_=price(kb,ship)
        except ValueError:unknown.add(ship);continue
        if msrp is None:unknown.add(ship);continue
        if name.casefold()!=b.casefold() and msrp<b_msrp:options.append((b_msrp-msrp,name,pledge or 'unnamed pledge',bool(lti),msrp))
    if not options:lines=[f'None of your imported ships has a lower pledge price than {b} (${b_msrp:,.2f}).']
    else:
        options.sort(key=lambda o:(o[0],not o[3],o[1]))
        lines=[f'Upgrading to {b} (${b_msrp:,.2f}) from ships in your imported pledges, cheapest standard CCU first:']
        lines.extend(f'- {name} (${msrp:,.2f}, {pledge}'+(', LTI' if lti else '')+f'): ${cost:,.2f}' for cost,name,pledge,lti,msrp in options[:15])
    if unknown:lines.append('No knowledge-base price for: '+', '.join(sorted(unknown)[:10]))
    lines.append('Standard CCU price is the pledge-price difference; sales, warbond CCUs and chains (/ccu-chain) can be cheaper. Check RSI before buying; nothing is purchased here.')
    return '\n'.join(lines)

def command(kb,verb,args):
    if verb=='/ccu-value':
        if len(args)!=2:raise ValueError('Use /ccu-value from ship | to ship.')
        return ccu_value(kb,*args)
    if verb=='/ccu-hangar':
        if len(args)!=1:raise ValueError('Use /ccu-hangar target ship.')
        return ccu_hangar(kb,args[0])
    return None
