"""Trade route helper in plain words: "best run from here with 96 SCU" (owner request 2026-12-21).

Typed or spoken. Answers from the UEX commodity prices already saved locally (market_cache, filled by automatic
knowledge sync and /market-cache), buy terminals at or near the telemetry location first, and always says how old
the prices are. Nothing is fetched, nothing is sent to the game, and no model is called.
"""
import math
import re
import time
from .trade_here import TIERS,cached,levels,search

SAVED_WINDOW=24*3600     # use caches saved in the last day; sync refreshes 8 commodities every 30 minutes
REPORT_AGE=48*3600       # and UEX reports up to two days old; the answer always says how old they are
SPOKEN=2;TYPED=5
NO_BUDGET=1e12

KIND=r"(?:trade|trading|cargo|hauling|haul|commodity|money[- ]?making)"
TRIP=r"(?:runs?|routes?|loops?)"
ASK=re.compile(r"\b"+KIND+r" "+TRIP+r"\b"
               r"|\b(?:best|good|top|most profitable|profitable)(?: "+KIND+r")? (?:"+TRIP+r"|trades?|hauls?)\b(?! ?(?:ships?|vehicles?)\b)"
               r"|\bwhat (?:should|can|do) (?:i|we) (?:haul|trade|carry)\b|\bwhere (?:should|can|do) (?:i|we) (?:trade|haul)\b"
               r"|\bwhat(?:'s| is) worth (?:hauling|trading)\b")
# Not a trade question: mission, combat, mining or racing "runs", or a check ("run a pre-flight check").
OTHER=re.compile(r"\b(?:mission|contract|bounty|mining|mine|salvage|race|racing|pre-?flight|check|diagnostic|test|bunker|delivery)\b")
SCU=re.compile(r"(\d+(?:\.\d+)?)\s*(k\s*)?scu\b")
MONEY=re.compile(r"(?:(?:budget|spend|spending|up to|with|have|got)\s+(?:of\s+)?)?(\d+(?:\.\d+)?)\s*(k|thousand|m|mil|million)?\s*(a?uec|credits)?\b")
ILLEGAL=re.compile(r"\b(?:illegal|contraband|smuggl\w+|black[- ]market)\b")
PLACE=re.compile(r"\b(?:from|at|starting at|out of)\s+(?P<place>[a-z0-9][a-z0-9 '\-]{1,59}?)(?=\s+(?:with|using|for|and|on|in my)\b|[?.!,]|$)")
HERE=frozenset(('here','this place','this station','where i am','where we are','my location','my current location'))


def clean(text):
    t=text.casefold().replace('\u2019',"'")
    t=re.sub(r'(?<=\d),(?=\d{3}\b)','',t)          # 96,000 -> 96000
    t=re.sub(r'^(?:(?:hey |ok |okay )?(?:nexus|copilot|co-pilot)[, ]+)?(?:please |can you |could you |tell me |give me |show me )*','',t.strip(),count=1)
    return re.sub(r'\s+',' ',t)


def parse(text):
    """{'scu': float|None, 'budget': float|None, 'place': str|None} for a trade-route question, else None; 'illegal'
    is added when illegal goods were asked for. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=200:return None
    t=clean(text)
    t,illegal=ILLEGAL.subn(' ',t);t=' '.join(t.split())
    if not ASK.search(t) or OTHER.search(t):return None
    scu=None;budget=None
    match=SCU.search(t)
    if match:
        scu=float(match[1])*(1000 if match[2] else 1)
        t=t[:match.start()]+' '+t[match.end():]
    for m in MONEY.finditer(t):
        # A bare number is only money with a unit ("200k", "50000 auec") or after budget/spend words.
        said=m.group(0).strip()
        if not (m[2] or m[3] or re.match(r'(?:budget|spend|spending|up to)\b',said)):continue
        unit={'k':1e3,'thousand':1e3,'m':1e6,'mil':1e6,'million':1e6}.get(m[2] or '',1)
        budget=float(m[1])*unit;break
    if scu is not None and not 0<scu<=1e6:return None
    if budget is not None and not 0<budget<=1e12:return None
    place=None
    match=PLACE.search(t)
    if match:
        name=match['place'].strip(" '-")
        name=re.sub(r'^(?:the|my)\s+','',name)
        if name and name not in HERE and not re.fullmatch(r'[\d. ]+',name):place=name
    return {'scu':scu,'budget':budget,'place':place,**({'illegal':True} if illegal else {})}


def ago(seconds):
    s=max(0,seconds)
    if s<90:return 'just now'
    if s<5400:return f'{s/60:.0f} minutes ago'
    if s<172800:return f'{s/3600:.0f} hours ago'
    return f'{s/86400:.0f} days ago'


def version_key(v):
    return tuple(int(n) for n in re.findall(r'\d+',v)[:4]),v


def stamp(row):
    t=row.get('date_modified') if isinstance(row,dict) else None
    return t if type(t) in (int,float) and math.isfinite(t) and 0<t<=253402300799 else None


def ship_cargo(kb,values):
    from .ship_catalog import by_class
    try:row=by_class(kb,values.get('ship_class'))
    except (OSError,ValueError):row=None
    cargo=row.get('cargo_capacity') if row else None
    return float(cargo) if type(cargo) in (int,float) and 0<cargo<=1e6 else None


def runs(kb,names,capacity,budget,now):
    """(profitable runs best first, all saved price sets, usable ones, game version or None) near names. No network."""
    records,_=cached(kb,now,math.inf)
    fresh=[r for r in records or () if now-r[1]<=SAVED_WINDOW]
    versions={r.get('game_version') for _,_,rows in fresh for r in rows if isinstance(r,dict) and isinstance(r.get('game_version'),str) and r['game_version'].strip()}
    if not versions:return [],records or [],fresh,None
    patch=max(versions,key=version_key)
    found,_,_=search(fresh,patch,capacity,budget,0,REPORT_AGE,names,now)
    return sorted(found,key=lambda f:f[:2]),records,fresh,patch


def judge(kb,found,values,names,*,illegal=False):
    """(runs allowed, each with minutes or None; illegal runs left out; runs whose boxes don't fit; largest box).

    Illegal goods stay out unless asked for; illegal='only' keeps nothing but runs carrying them. With travel times known, runs from the same place are ranked by profit
    an hour."""
    from .market_all import distances
    from .ship_catalog import by_class
    from .trade_facts import fitting,minutes,ship_facts
    from .trade_here import closeness
    try:record=by_class(kb,(values or {}).get('ship_class'))
    except (OSError,ValueError):record=None
    speed,largest=ship_facts(record);far=distances(kb)
    start=next((f[-2] for f in found if closeness(f[-2],names)==0),None)
    kept=[];banned=unfit=0
    for f in found:
        buy,sell=f[-2],f[-1]
        shady=bool(buy.get('illegal') or sell.get('illegal'))
        if shady and not illegal:banned+=1;continue
        if illegal=='only' and not shady:continue
        sizes=fitting(buy,sell,largest)
        if sizes is not None and (not sizes or f[5]<min(sizes)):unfit+=1;continue
        here=None if f[0]==0 else start
        took=None if f[0] and here is None else minutes(here,buy,sell,far,speed)
        kept.append((f,took,sizes))
    kept.sort(key=lambda k:(k[0][0],0,-k[0][6]/k[1]) if k[1] else (k[0][0],1,-k[0][6]))
    return kept,banned,unfit,largest


def reply(kb,ask,values=None,*,spoken=False,now=None,marks=None):
    """Plain-language answer from saved prices. values: latest fresh telemetry ({} when not connected)."""
    values=values or {};now=time.time() if now is None else now
    if ask.get('place'):
        try:names=levels(ask['place'].title())
        except ValueError:return 'I did not catch the place. Try: best run from Area18 with 96 SCU.'
        where=names[-1]
    else:
        live=values.get('location_names')
        if not (isinstance(live,tuple) and live and all(isinstance(n,str) and n.strip() for n in live)):
            return ('I do not know where you are yet. Connect game telemetry, or name the place: best '
                    +('illegal trade ' if ask.get('illegal') else '')+'run from Area18 with 96 SCU.')
        names=[n.strip() for n in live][:8];where=names[-1]
    capacity=ask.get('scu');cargo_note=''
    if capacity is None:
        capacity=ship_cargo(kb,values)
        if capacity is None:return 'How much cargo? Say for example: best run from here with 96 SCU.'
        cargo_note=f' (your ship holds {capacity:g} SCU)'
    budget=ask.get('budget');balance=values.get('actor_uec_balance');budget_note=''
    if budget is None and type(balance) is int and balance>0:budget=float(balance);budget_note=' with your balance'
    if budget is None:budget=NO_BUDGET;budget_note=' (budget not limited; add one, for example "with 200k")'
    found,records,fresh,patch=runs(kb,names,capacity,budget,now)
    if not records:
        return ('I have no saved commodity prices yet. They fill in with automatic knowledge sync (Diagnostics), '
                'or type /market-cache followed by a commodity name.')
    if not fresh:
        return (f'My saved prices are old: the newest was saved {ago(now-max(r[1] for r in records))}. '
                'Turn on automatic knowledge sync in Diagnostics, or refresh with /market-cache, then ask again.')
    if patch is None:return 'The saved prices have no game version, so I cannot match them. Refresh prices and ask again.'
    only=ask.get('illegal')=='only'
    head=f'Best {"illegal " if only else ""}run from {where} with {capacity:g} SCU{cargo_note}{budget_note}'
    judged,banned,unfit,_=judge(kb,found,values,names,illegal=ask.get('illegal',False))
    left_out=''
    if banned:left_out+=f' I left out {banned} run{"s" if banned!=1 else ""} carrying illegal goods; ask for illegal trade runs to see them.'
    if unfit:left_out+=f' I left out {unfit} whose box sizes do not fit.'
    if only and found and not judged:return head+': no profitable run with illegal goods in my saved prices from here.'+left_out
    if not judged and found:return head+': nothing I can recommend.'+left_out
    if not found:
        return (head+f': nothing profitable in the {len(fresh)} commodities I have prices for (game version {patch}). '
                'Try another place, a bigger budget, or let price sync run longer.')
    picks=judged[:SPOKEN if spoken else TYPED]
    from .trade_facts import dangers,warnings
    try:marked=dangers(marks)
    except OSError:marked=[]
    danger=warnings([row for k in picks for row in k[0][-2:]],marked)
    def extra(k):
        f,took,sizes=k;text=''
        if f[-2].get('illegal') or f[-1].get('illegal'):text+=' Illegal cargo.'
        if took:text+=f' About {took:.0f} minutes, {f[6]*60/took:,.0f} aUEC an hour.'
        if sizes:text+=f' Boxes up to {max(sizes)} SCU.'
        sold=f[-1].get('scu_sell')
        if not (type(sold) in (int,float) and sold>0):text+=' Demand there is not reported.'
        return text
    def line(k):
        f=k[0]
        tier,_,commodity,buy,sell,units,net,_,_,system,fetched,origin,target=f
        reported=[t for t in (stamp(origin),stamp(target)) if t is not None]
        age=f'prices reported {ago(now-min(reported))}' if reported else 'report age unknown'
        jump=f', needs a jump to {system}' if system else ''
        return commodity,buy,sell,units,net,jump,age,ago(now-fetched),tier
    if spoken:
        commodity,buy,sell,units,net,jump,age,saved,tier=line(picks[0])
        text=(f'{head}: {commodity}. Buy {units} SCU at {buy}, sell at {sell}{jump}, about {net:,.0f} aUEC profit.{extra(picks[0])} '
              f'{age.capitalize()}, saved {saved}.')
        if danger:text+=' '+danger[0]
        if tier: text+=f' Nothing better starts right at {where}; that buy is {TIERS[tier].lower()}.'
        if len(picks)>1:
            c2,_,s2,_,n2,_,_,_,_=line(picks[1]);text+=f' Next best: {c2} to {s2}, about {n2:,.0f}.'
        return text+(' I left out illegal goods.' if banned else '')+' Check prices in game before you buy.'
    lines=[head+f': from {len(fresh)} saved UEX commodity price sets, game version {patch}. Community reports, not live prices.']
    for n,k in enumerate(picks,1):
        commodity,buy,sell,units,net,jump,age,saved,tier=line(k)
        lines.append(f'{n}. {commodity}: buy {units} SCU at {buy} ({TIERS[tier].lower()}), sell at {sell}{jump}. About {net:,.0f} aUEC profit; {age}, saved {saved}.{extra(k)}')
    lines.extend(danger)
    if left_out:lines.append(left_out.strip())
    lines.append('Times are estimates from orbit distances and five minutes at each end.')
    stale=len(records)-len(fresh)
    if stale:lines.append(f'{stale} commodities were skipped because their prices were saved more than a day ago.')
    lines.append('Single trips only. Check prices, stock, legality and travel time in game before buying. For full control use /trade-here or /trade-loop.')
    return '\n'.join(lines)
