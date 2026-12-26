"""Mission standing, community price spreads and fuel arithmetic."""
import math
from .gameplay import records, numeric, provenance, at
from .player_tools import label, amount, player_records

HELP='/standing-set faction | numeric standing; /missions-standing keyword; /market-spread commodity | patch | capacity | budget | fees; /fuel-legs usable fuel | reserve | leg fuel,...; /combo mission reward | trade net | total costs | minutes'


def mission_standing(kb,term):
    standings={n.casefold():float(v) for n,v in player_records(kb,'standing')}
    rows=[]
    for r in records(kb,'missions'):
        if not (r.get('released') is True and r.get('illegal') is False and r.get('not_for_release') is not True and r.get('work_in_progress') is not True):continue
        if term.casefold() not in ' '.join(str(r.get(k) or '') for k in ('title','description','name')).casefold():continue
        faction=at(r,'faction','name'); val=standings.get(faction.casefold()) if isinstance(faction,str) else None
        lo,hi=r.get('min_standing'),r.get('max_standing')
        # The numeric bounds are reported, not assumed to use the player's reputation scale.
        state='standing unknown'
        if val is not None and numeric(lo) and numeric(hi) and lo<=hi:
            state='within entered bounds' if lo<=val<=hi else 'outside entered bounds'
        elif val is not None and isinstance(lo,dict) and numeric(lo.get('min_reputation')):
            state='lower tier threshold met; upper tier unverified' if val>=lo['min_reputation'] else 'below lower tier threshold'
        rows.append((state,r,faction,lo,hi))
    rows.sort(key=lambda x:(['within entered bounds','lower tier threshold met; upper tier unverified','standing unknown','below lower tier threshold','outside entered bounds'].index(x[0]),-(x[1].get('reward_min') if numeric(x[1].get('reward_min')) else 0)))
    return '\n'.join(['Snapshot standing comparison only. Enter values on the same scale as the reported bounds; dictionary tiers specify minimum reputation, not a maximum ceiling; prerequisites, rank, crime stat and availability are not established.']+[f"{r.get('title') or r.get('name')}: {f or 'unknown faction'} [{lo}, {hi}] {state}{provenance(r)}" for state,r,f,lo,hi in rows[:15]])


def spread_candidates(rows,commodity,patch,capacity,budget,fees,*,now=None,max_age=None,origin=None,limit=10):
    from datetime import datetime, timezone
    if not isinstance(patch,str) or not patch.strip() or patch.casefold()=='unknown':
        raise ValueError('An explicit known patch is required.')
    eligible=[r for r in rows if isinstance(r,dict) and str(r.get('commodity_name','')).casefold()==commodity.casefold() and r.get('game_version')==patch and isinstance(r.get('terminal_name'),str) and r['terminal_name'].strip()]
    if len(eligible)>500: raise ValueError('Too many terminal records; narrow the query.')
    # Names are the available terminal identity in cached and live reports.
    groups={}
    for r in eligible:
        groups.setdefault(r['terminal_name'].strip().casefold(),[]).append(r)
    unique=[]; conflicts=0
    fields=('price_buy','price_sell','scu_buy','scu_sell','status_sell')
    def projection(r):
        return tuple(v if numeric(v) and v>=0 else None for v in (r.get(k) for k in fields))
    def timestamp(r):
        t=r.get('date_modified')
        return t if numeric(t) and 0<t<=253402300799 else None
    for group in groups.values():
        # Never cherry-pick the most profitable conflicting observation.
        if len({projection(r) for r in group})!=1:
            conflicts+=1
            continue
        unique.append(max(group,key=lambda r:timestamp(r) or 0))
    now=datetime.now(timezone.utc).timestamp() if now is None else now
    if max_age is not None:
        if not numeric(max_age) or max_age<=0:raise ValueError('Positive source age limit required.')
        unique=[r for r in unique if timestamp(r) is not None and 0<=now-timestamp(r)<=max_age]
    def age(r):
        t=timestamp(r)
        if t is None:return 'age unknown'
        if t>now:return 'future timestamp; freshness unknown'
        return f'{(now-t)/3600:.1f}h old'
    results=[]
    for a in unique:
        buy=a.get('price_buy'); stock=a.get('scu_buy')
        if origin is not None and not origin(a):continue
        if not numeric(buy) or buy<=0 or not numeric(stock) or stock<=0:continue
        for b in unique:
            sell=b.get('price_sell'); demand=b.get('scu_sell')
            if a is b or not numeric(sell) or sell<=buy:continue
            # UEX often reports no demand figure at all. With a sell status below 7 (full) the terminal still buys.
            if not numeric(demand) or demand<=0:
                if b.get('status_sell') not in (1,2,3,4,5,6):continue
                demand=math.inf
            units=math.floor(min(capacity,stock,demand,(budget-fees)/buy))
            if units<=0:continue
            net=units*(sell-buy)-fees
            if net>0 and math.isfinite(net):results.append((net,a['terminal_name'],b['terminal_name'],units,age(a),age(b)))
    results.sort(reverse=True)
    return results[:limit],conflicts


def spread(rows,commodity,patch,capacity,budget,fees):
    results,conflicts=spread_candidates(rows,commodity,patch,capacity,budget,fees)
    lines=['UEX reported-price spread candidates, exact requested patch only. Reported stock and forecast demand are not live guarantees; no route, legality or travel-time validation.']
    if conflicts:lines.append(f'Excluded {conflicts} conflicting terminal name group(s); verify terminal identity and quotes manually.')
    if not results:lines.append('No profitable pair with matching patch and positive reported stock/demand.')
    else:
        lines.extend(f'{a} → {b}: {n} SCU, estimated net {v:,.2f} aUEC; source quote ages: buy {buy_age}, sell {sell_age}' for v,a,b,n,buy_age,sell_age in results[:10])
    lines.append('Source quote age is separate from cache retrieval age; verify prices and timestamps before trading.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb=='/standing-set' and len(args)==2:
        v=float(args[1]);
        if not math.isfinite(v) or abs(v)>1e12:raise ValueError('Invalid standing.')
        player_records(kb,'standing',label(args[0]),str(v));return 'Saved player-declared numeric standing (not synced).'
    if verb=='/missions-standing' and len(args)==1:return mission_standing(kb,args[0])
    if verb=='/market-spread' and len(args)==5:
        from .market import fetch_prices
        commodity,patch=args[:2];cap,budget,fees=map(amount,args[2:]);
        if fees>budget:raise ValueError('Fees exceed budget.')
        try:return spread(fetch_prices(commodity),commodity,patch,cap,budget,fees)
        except (OSError,ValueError) as exc:return f'UEX lookup unavailable or invalid ({type(exc).__name__}); no live result.'
    if verb=='/fuel-legs' and len(args)==3:
        fuel,reserve=map(amount,args[:2]);legs=[amount(n) for n in args[2].split(',')]
        if reserve>=fuel or not 1<=len(legs)<=100:raise ValueError('Enter fuel above reserve and up to 100 legs.')
        remain=fuel;lines=['Manual leg fuel budget; suggested stops require confirmed refueling access.']
        for i,leg in enumerate(legs,1):
            if leg>fuel-reserve:return '\n'.join(lines+[f'Leg {i} exceeds full usable fuel budget; find a shorter leg.'])
            if remain-leg<reserve:lines.append(f'Before leg {i}: refuel to entered full capacity if available; otherwise route unverified.');remain=fuel
            remain-=leg;lines.append(f'After leg {i}: {remain:g} fuel units')
        return '\n'.join(lines)
    if verb=='/combo' and len(args)==4:
        reward,costs,mins=map(amount,(args[0],args[2],args[3]));trade=float(args[1])
        if not math.isfinite(trade) or abs(trade)>1e12:raise ValueError('Trade net out of range.')
        if mins<=0:raise ValueError('Minutes must be positive.')
        net=reward+trade-costs;rate=net/mins*60
        if not math.isfinite(rate):raise ValueError('Rate out of range.')
        return f'Combined estimated net {net:,.2f} aUEC; {rate:,.2f} per hour. User-entered independent trade net and mission reward; do not double count cargo or fees.'
    return None
