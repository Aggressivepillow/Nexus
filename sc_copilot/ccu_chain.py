"""Manual pledged upgrade graph, not live RSI pricing or entitlement."""
from decimal import Decimal
from heapq import heappop,heappush
from .condition_planner import name
from .engineering import decode

def money(x):
    if type(x) not in (int,float) or not 0<=x<=10**9:raise ValueError('Enter a nonnegative numeric currency amount.')
    d=Decimal(str(x))
    if d!=d.quantize(Decimal('.01')):raise ValueError('Use at most two decimal places.')
    return int(d*100)

def validate(obj):
    if not isinstance(obj,dict) or set(obj)!={'currency','start','target','credit','ships','upgrades'}:
        raise ValueError('Expected currency, start, target, credit, ships and upgrades.')
    currency=obj['currency']
    if not isinstance(currency,str) or len(currency)!=3 or not currency.isascii() or not currency.isalpha() or currency!=currency.upper():
        raise ValueError('Use a three-letter uppercase currency.')
    ships=obj['ships'];upgrades=obj['upgrades']
    if not isinstance(ships,list) or not 2<=len(ships)<=64 or not isinstance(upgrades,list) or len(upgrades)>256:
        raise ValueError('Use 2–64 ships and up to 256 entered upgrade options.')
    values={}
    for s in ships:
        if not isinstance(s,dict) or set(s)!={'name','value'}:raise ValueError('Ship needs name and declared value.')
        n=name(s['name']).casefold()
        if n in values:raise ValueError('Duplicate ship.')
        values[n]=(name(s['name']),money(s['value']))
    start,target=(name(obj[k]).casefold() for k in ('start','target'))
    if start not in values or target not in values or values[start][1]>=values[target][1]:raise ValueError('Choose known start and higher-value target.')
    credit=money(obj['credit']);edges={};seen=set()
    for u in upgrades:
        if not isinstance(u,dict) or set(u)!={'from','to','price','kind','confirmed'} or type(u['confirmed']) is not bool:
            raise ValueError('Upgrade requires from, to, price, kind and confirmed.')
        a,b=(name(u[k]).casefold() for k in ('from','to'));kind=u['kind'];cost=money(u['price'])
        if a not in values or b not in values or values[a][1]>=values[b][1] or kind not in ('owned','credit-eligible','cash-only'):
            raise ValueError('Each upgrade must increase entered ship value and have a known payment kind.')
        if kind=='owned' and cost!=0:raise ValueError('Owned upgrades must have zero additional price.')
        key=(a,b,kind)
        if key in seen:raise ValueError('Duplicate upgrade option.')
        seen.add(key)
        if u['confirmed']:edges.setdefault(a,[]).append((b,kind,cost))
    return currency,values,start,target,credit,edges


def plan(obj):
    currency,values,start,target,credit,edges=validate(obj)
    # Track nondominated eligible-credit and cash-only totals. Strictly rising values
    # preclude cycles or consuming the same owned upgrade twice in a single chain.
    states={start:{(0,0):[]}};count=1;work=0
    for a in sorted(values,key=lambda k:(values[k][1],k)):
        for (eligible,cash),path in list(states.get(a,{}).items()):
            for b,kind,cost in edges.get(a,[]):
                if values[b][1]>values[target][1]:continue
                e=eligible+(cost if kind=='credit-eligible' else 0);c=cash+(cost if kind=='cash-only' else 0)
                dest=states.setdefault(b,{})
                work+=1+2*len(dest)
                if work>1000000:raise ValueError('Upgrade comparison limit reached; reduce options.')
                if any(x<=e and y<=c for x,y in dest):continue
                for old in [k for k in dest if e<=k[0] and c<=k[1]]:del dest[old]
                dest[e,c]=path+[(values[a][0],values[b][0],kind,cost)]
                count+=1
                if count>100000:raise ValueError('Upgrade search limit reached; reduce options.')
    if target not in states:return 'No confirmed entered upgrade chain reaches the target.'
    (e,c),path=min(states[target].items(),key=lambda kv:(kv[0][1]+max(0,kv[0][0]-credit),sum(kv[0]),len(kv[1]),kv[0]))
    lines=[f'Manual {currency} upgrade chain — lowest additional cash under entered credit rules.']
    lines.extend(f'{a} → {b}: {kind}, {cost/100:.2f} {currency}' for a,b,kind,cost in path)
    lines.append(f'Additional cash {(c+max(0,e-credit))/100:.2f} {currency}; credit used {min(e,credit)/100:.2f}; total new upgrade price {(e+c)/100:.2f}.')
    lines.append('Owned upgrades are declared already acquired, not verified. Excludes tax and buyback restrictions; confirm each quote, eligibility, stock and credit rule with RSI. No purchase or pledge changes.')
    return '\n'.join(lines)

def command(kb,verb,args):
    if verb!='/ccu-chain':return None
    if len(args)!=1:raise ValueError('Use /ccu-chain JSON scenario.')
    return plan(decode(args[0]))
