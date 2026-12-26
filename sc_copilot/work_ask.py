"""Missions or trading, in plain words: "should I run missions or trade?", "what pays best for the next hour?".

Compares the player's own finished contracts (session_log: pay seen on screen and time tracked) with the best trade
run from the saved UEX prices near them (trade_ask), and lists what they recorded in the activity ledger. A trade run
gets an hourly rate only when its travel time is known (the player's /leg-set times or learned direct trips);
otherwise the answer says how fast the run must be to beat the contracts. Past results, not a forecast or a list of
contracts available now. Nothing is fetched, nothing is sent to the game, and no model is called.
"""
import re
import time
from statistics import median
from .trade_ask import NO_BUDGET,SCU,ago,runs,ship_cargo,stamp

SPOKEN=1;TYPED=4
FEW=3                # fewer timed runs than this are called out as a small sample
MISSIONS=r"(?:missions?|contracts?|bount(?:y|ies)|jobs?)"
TRADE=r"(?:trad(?:e|ing)|haul(?:ing)?|cargo(?: runs?)?)"
MONEY=r"(?:money|cash|credits|a?uec)"
ASK=(re.compile(r"\b"+MISSIONS+r"\b[^?]{0,20}\b(?:or|vs\.?|versus)\b[^?]{0,20}\b"+TRADE+r"\b|\b"+TRADE+r"\b[^?]{0,20}\b(?:or|vs\.?|versus)\b[^?]{0,20}\b"+MISSIONS+r"\b"),
     re.compile(r"\b(?:what|which)(?:'s| is| are)? (?:pays|paying|makes|earns|earning)(?: me| us)? (?:the )?(?:best|most)\b"),
     re.compile(r"\b(?:best|fastest|quickest|good) way (?:for (?:me|us) )?to (?:make|earn) (?:some |more )?"+MONEY+r"\b"),
     re.compile(r"\b(?:which|what)(?:'s| is| are)? (?:of )?(?:my )?(?:best(?: paying)? )?"+MISSIONS+r" (?:pays?|paid|earns?|earned)(?: me| us)? (?:the )?(?:best|most)\b"),
     re.compile(r"\bmy best(?:[- ]paying)? "+MISSIONS+r"\b"),
     re.compile(r"\bplan (?:my|our|the) (?:next )?(?:(?:\d+(?:\.\d+)?|an|one|two|three|half an) )?(?:hours?|minutes?|evening|night|session)\b"),
     re.compile(r"^plan\b.*\b"+MISSIONS+r"\b.*\b"+TRADE+r"\b|^plan\b.*\b"+TRADE+r"\b.*\b(?:"+MISSIONS+r"|refuel(?:ing|ling)?|fuel stops?)\b"))
PLAN=ASK[-2:]        # these want one timed plan (run_plan.session), not a comparison
ONLY=re.compile(r"\b"+MISSIONS+r"\b")
WORDS={'an':1,'a':1,'one':1,'two':2,'three':3,'four':4,'half an':0.5}
TIME=re.compile(r"\b(\d{1,3}(?:\.\d+)?|half an|an|a|one|two|three|four) ?(hours?|hrs?|minutes?|mins?)\b")
# How another ship, item or event pays, or a guide question, stays with the model and its evidence.
OTHER=re.compile(r"\b(?:ships?|weapons?|who|event|real money|store|pledge)\b")


def clean(text):
    t=re.sub(r'\s+',' ',text.casefold().replace('\u2019',"'").strip())
    return re.sub(r'^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you |tell me )*','',t,count=1).rstrip('?.! ')


def parse(text):
    """{'minutes': float|None, 'trade': bool} for a missions-or-trade earning question, plus 'plan': True, 'scu' and 'contracts' (False
    for a cargo run only) when it asks for a plan, else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=160:return None
    t=clean(text)
    if t.startswith('/') or OTHER.search(t) or not any(p.search(t) for p in ASK):return None
    minutes=None;match=TIME.search(t)
    if match:
        amount=WORDS.get(match[1]);amount=float(match[1]) if amount is None else amount
        minutes=amount*(60 if match[2].startswith('h') else 1)
        if not 1<=minutes<=1440:minutes=None
    elif re.search(r'\bnext hour\b',t):minutes=60.0
    if any(p.search(t) for p in PLAN):
        said=SCU.search(re.sub(r'(?<=\d),(?=\d{3}\b)','',t));scu=float(said[1])*(1000 if said[2] else 1) if said else None
        return {'minutes':minutes,'trade':True,'plan':True,'scu':scu if scu and scu<=1e6 else None,
                'contracts':ONLY.search(t) is not None or not re.search(TRADE,t)}
    return {'minutes':minutes,'trade':ASK[0].search(t) is not None or not ONLY.search(t)}


def contracts(sessions):
    """The player's finished contracts grouped by title, best pay per tracked hour first, then best pay.

    [{'title','count','pay' median,'timed','minutes' median or None,'hourly' or None}]; unpaid ones are left out,
    since the log can't tell a zero reward from a payout it did not see."""
    groups={}
    for s in sessions:
        for c in s.contracts:
            if c['payout']>0:groups.setdefault(c['title'].casefold(),[]).append(c)
    found=[]
    for entries in groups.values():
        timed=[c for c in entries if c.get('seconds')]
        hours=sum(c['seconds'] for c in timed)/3600
        found.append({'title':entries[-1]['title'],'count':len(entries),'pay':median(c['payout'] for c in entries),'timed':len(timed),
                      'minutes':median(c['seconds'] for c in timed)/60 if timed else None,
                      'hourly':sum(c['payout'] for c in timed)/hours if timed else None})
    return sorted(found,key=lambda g:(g['hourly'] is None,-(g['hourly'] or 0),-g['pay'],g['title']))


def fold(value):
    return re.sub(r'[^a-z0-9]','',value.casefold()) if isinstance(value,str) else ''


def legs(kb,trips=None):
    """{(folded origin, folded destination): (minutes, how it is known)}. trips: trip_learning.samples groups."""
    from .trip_learning import MIN_TRIPS
    found={}
    with kb.connect() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='plan_legs'").fetchone():
            for a,b,minutes in db.execute('SELECT origin,destination,minutes FROM plan_legs LIMIT 2001'):
                if type(minutes) in (int,float) and 0<minutes<=10080:found[fold(a),fold(b)]=(float(minutes),'your saved time')
    for (a,b),seconds in (trips or {}).items():
        if len(seconds)>=MIN_TRIPS:found.setdefault((fold(a),fold(b)),(median(seconds)/60,f'median of your {len(seconds)} trips'))
    return found


def names(row,terminal):
    return [fold(row.get(f)) for f in ('space_station_name','city_name','outpost_name','terminal_name') if fold(row.get(f))]+[fold(terminal)]


def travel(run,known):
    """(minutes, how it is known) for a trade_here run, or None."""
    _,_,_,buy,sell,_,_,_,_,_,_,origin,target=run
    return next((known[a,b] for a in names(origin,buy) for b in names(target,sell) if (a,b) in known),None)


def trade(kb,values,now,trips=None):
    """(run line pieces or None, why there is none)."""
    live=values.get('location_names')
    if not (isinstance(live,tuple) and live and all(isinstance(n,str) and n.strip() for n in live)):
        return None,'I can only compare trading while game telemetry shows where you are.'
    capacity=ship_cargo(kb,values)
    if capacity is None:return None,'I do not know your ship\'s cargo space, so there is no trade run to compare.'
    balance=values.get('actor_uec_balance')
    found,records,fresh,_=runs(kb,[n.strip() for n in live][:8],capacity,float(balance) if type(balance) is int and balance>0 else NO_BUDGET,now)
    if not fresh:return None,('The saved commodity prices are more than a day old' if records else 'I have no saved commodity prices')+', so there is no trade run to compare.'
    from .trade_ask import judge
    found=[k[0] for k in judge(kb,found,values,[n.strip() for n in live][:8])[0]]   # no illegal goods or boxes that do not fit
    if not found:return None,'I see no profitable trade run from here in the saved prices.'
    best=found[0];time_known=travel(best,legs(kb,trips))
    return {'commodity':best[2],'buy':best[3],'sell':best[4],'units':best[5],'net':best[6],'system':best[9],'time':time_known,
            'reported':min((t for t in (stamp(best[11]),stamp(best[12])) if t is not None),default=None)},''


def ledger(kb):
    """(patch, [(activity, net per hour, runs)]) from the newest patch in the player's activity ledger, best first."""
    from .activity_history import statistics
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='activity_history'").fetchone():return '',[]
        row=db.execute('SELECT version FROM activity_history ORDER BY id DESC LIMIT 1').fetchone()
    return (row[0],[(s['activity'],s['net_per_hour'],s['attempts']) for s in statistics(kb,row[0]) if s['net_per_hour']>0]) if row else ('',[])


def fuel(values,limits=None):
    from .glance import DEFAULT_LIMITS,number,percent_level
    low=[f'{label} {values[k]:.0f}%' for k,label in (('quantum_fuel_pct','quantum'),('hydrogen_fuel_pct','hydrogen'))
         if number(values.get(k)) and percent_level(k,values[k],limits or DEFAULT_LIMITS)!='ok']
    return 'Refuel first: '+' and '.join(low)+'.' if low else ''


def rate(value):
    return f'{value:,.0f} aUEC an hour'


def reply(kb,ask,values=None,sessions=(),*,trips=None,limits=None,spoken=False,now=None):
    """Plain-language comparison. values: latest fresh telemetry ({} when not connected); sessions: the session log."""
    values=values or {};now=time.time() if now is None else now
    done=contracts(sessions);best=done[0] if done else None
    if ask.get('plan'):
        from .run_plan import session
        planned=session(kb,values,done if ask['contracts'] else [],ask['minutes'],scu=ask['scu'],trips=trips,spoken=spoken,now=now)
        if planned:return planned
    run,why=trade(kb,values,now,trips) if ask['trade'] else (None,'')
    patch,recorded=ledger(kb)
    if not done and run is None and not recorded:
        return ('I have no paid contracts in your session log yet, so I can\'t say what pays you best. Track contracts with game telemetry '
                'connected and I will learn what they pay and how long they take.'+(' '+why if why else ''))
    lines=[]
    timed=best is not None and best['hourly'] is not None
    if best is not None:
        runs_text=f'{best["count"]} finished' if best['count']!=1 else 'one finished'
        if timed:lines.append(f'Your best contract so far is {best["title"]}: about {rate(best["hourly"])}, typically {best["pay"]:,.0f} aUEC in {best["minutes"]:.0f} minutes ({runs_text}).')
        else:lines.append(f'Your best paid contract so far is {best["title"]}: typically {best["pay"]:,.0f} aUEC ({runs_text}). I have no time for it yet.')
        minutes=ask['minutes']
        if minutes and timed:
            fits=int(minutes//best['minutes']) if best['minutes'] else 0
            lines.append(f'In {minutes:.0f} minutes that is about {fits} run'+('s' if fits!=1 else '')+f', {fits*best["pay"]:,.0f} aUEC.' if fits else f'It usually takes longer than {minutes:.0f} minutes.')
    elif ask['trade'] or not recorded:lines.append('I have no paid contracts in your session log yet.')
    if run is not None:
        text=f'Best trade run from here: {run["units"]} SCU of {run["commodity"]} from {run["buy"]} to {run["sell"]}'+(f' in {run["system"]}' if run['system'] else '')+f', about {run["net"]:,.0f} aUEC profit'
        if run['time']:
            minutes,source=run['time'];hourly=run['net']/minutes*60
            text+=f' in {minutes:.0f} minutes of travel ({source}), about {rate(hourly)} one way before loading and the trip back.'
            if timed:text+=' On those numbers '+('trading' if hourly>best['hourly'] else 'the contract')+' pays more.'
        elif timed:text+=f'. I do not know the travel time: it beats your contract only if the whole run takes under {run["net"]/best["hourly"]*60:.0f} minutes.'
        else:text+='. I do not know the travel time, so there is no hourly rate.'
        lines.append(text)
        lines.append(f'Prices were reported {ago(now-run["reported"])}; check them in game before you buy.' if run['reported'] else 'The price age is unknown; check in game before you buy.')
    elif why and (not spoken or not timed):lines.append(why)
    if recorded and (not spoken or best is None):
        lines.append(f'From your activity records ({patch}): '+', '.join(f'{name} {rate(value)} over {count} run'+('s' if count!=1 else '') for name,value,count in recorded[:1 if spoken else 3])+'.')
    first=fuel(values,limits)
    if first:lines.append(first)
    if spoken:return ' '.join(lines)
    others=done[1:TYPED]
    if others:
        lines.append('Your other contracts:')
        lines+=[f'- {g["title"]}: typically {g["pay"]:,.0f} aUEC'+(f' in {g["minutes"]:.0f} min, {rate(g["hourly"])}' if g['hourly'] is not None else ', no time recorded')+f' ({g["count"]} finished)' for g in others]
    if timed and best['timed']<FEW:lines.append(f'Only {best["timed"]} timed run'+('s' if best['timed']!=1 else '')+' behind that rate, so treat it as a rough guide.')
    lines.append('Based on what you finished before: pay seen within a minute of finishing, and time while the contract was tracked. It does not show which contracts are available now.')
    return '\n'.join(lines)
