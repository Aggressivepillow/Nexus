"""More trade questions in plain words (owner request 2026-12-26): where to sell what you hold, a mixed load, a
run with several stops, price history, how to load boxes, and places you mark as dangerous.

Answers come from the saved UEX prices; only the price history asks UEX, and only when you ask for it. No model,
nothing sent to the game.
"""
import math
import re
import statistics
import time

from .trade_ask import ILLEGAL,NO_BUDGET,REPORT_AGE,SAVED_WINDOW,ago,clean,parse as run_question,ship_cargo,stamp,version_key
from .trade_here import cached,closeness,levels
from .trade_facts import (LOADING,SPEED,dangers,fitting,mark,minutes,ship_facts,unmark,usual_boxes,warnings)

_PLACE=r"[a-z0-9][a-z0-9 '\-]{1,59}?"
SELL=re.compile(r"(?:where|who) (?:can|should|do|could) (?:i|we) (?:sell|offload|unload) (?:my |the |these |this )?(?P<scu>\d+(?:\.\d+)?) ?scu (?:of )?(?P<name>[a-z][a-z ']{1,40})")
MIX=re.compile(r"\b(?:mixed (?:cargo |trade )?(?:load|run|haul)|fill (?:my |the )?(?:cargo )?hold|best mix(?:ed)?(?: load| cargo)?)\b")
MULTI=re.compile(r"\b(?:multi[- ]?stop|(?:two|three|2|3)[- ]stop|chain(?:ed)?)(?: trade| cargo| hauling)? (?:run|route|trip)\b")
HISTORY=re.compile(r"(?:(?:what(?:'s| is)|show me|show) (?:the )?)?(?:price (?:history|trend)s?|trend) (?:of|for|on) (?P<name>[a-z][a-z ']{1,40}?)(?: at (?P<place>"+_PLACE+r"))?")
LOAD=re.compile(r"(?:how (?:should|do) (?:i|we) load|(?:what is |show me )?(?:my |the )?loading plan(?: for)?|what boxes (?:should|do) (?:i|we) (?:get|request|need)(?: for)?)(?: (?P<scu>\d+) ?scu)?(?: of [a-z ']+)?")
MARK=re.compile(r"mark (?P<place>"+_PLACE+r") as (?:dangerous|unsafe|a danger)(?:[,:;] ?(?P<note>.{1,120}))?")
UNMARK=re.compile(r"(?:unmark|clear the warning (?:for|on|about)|forget the danger at) (?P<place>"+_PLACE+r")")
DANGERS=re.compile(r"(?:list|show|what are)(?: me)? (?:my |the )?(?:dangerous places|danger (?:spots|list|marks))")
AT=re.compile(r"\b(?:from|at|out of) (?P<place>"+_PLACE+r")(?=\s+(?:with|using|for|and)\b|[?.!,]|$)")


def parse(text):
    """{'kind': ..., ...} for one of these questions, else None. Pure."""
    if not isinstance(text,str) or not 3<=len(text.strip())<=200 or text.lstrip().startswith('/'):return None
    t=clean(text).rstrip(' ?.!')
    if m:=MARK.fullmatch(t):return {'kind':'mark','place':m['place'],'note':m['note'] or ''}
    if m:=UNMARK.fullmatch(t):return {'kind':'unmark','place':m['place']}
    if DANGERS.fullmatch(t):return {'kind':'dangers'}
    if m:=SELL.fullmatch(t):
        return {'kind':'sell','scu':float(m['scu']),'name':m['name'].strip()} if 0<float(m['scu'])<=1e6 else None
    if m:=HISTORY.fullmatch(t):return {'kind':'history','name':m['name'].strip(),'place':m['place']}
    if m:=LOAD.fullmatch(t):return {'kind':'load','scu':int(m['scu']) if m['scu'] else None}
    kind='multi' if MULTI.search(t) else 'mix' if MIX.search(t) else None
    if kind is None:return None
    illegal=bool(ILLEGAL.search(t));t=' '.join(ILLEGAL.sub(' ',t).split())
    scu=re.search(r'(\d+) ?scu\b',t)
    money=re.search(r'\b(\d+(?:\.\d+)?) ?(k|m|mil|million)\b(?! ?scu)',t)
    place=AT.search(t)
    place=place['place'] if place and place['place'] not in ('here','my location','this station') else None
    return {'kind':kind,'scu':float(scu[1]) if scu else None,'place':place,
            'budget':float(money[1])*(1e3 if money[2]=='k' else 1e6) if money else None,**({'illegal':True} if illegal else {})}


def _current(kb,now):
    """{commodity: rows} of the newest saved game version, rows no older than two days."""
    records,_=cached(kb,now,SAVED_WINDOW)
    versions={r.get('game_version') for _,_,rows in records or () for r in rows if isinstance(r,dict) and r.get('game_version')}
    if not versions:return {}
    patch=max(versions,key=version_key)
    out={}
    for name,_,rows in records:
        keep=[r for r in rows if isinstance(r,dict) and r.get('game_version')==patch and r.get('terminal_name')
              and (stamp(r) or 0)>=now-REPORT_AGE]
        if keep:out[name]=keep
    return out


def _positive(v):
    return type(v) in (int,float) and math.isfinite(v) and v>0


def _buys(row):
    return _positive(row.get('price_buy')) and _positive(row.get('scu_buy'))


def _takes(row):
    """How much a terminal will buy: the reported demand, unlimited when not reported, 0 when full or not buying."""
    if not _positive(row.get('price_sell')):return 0
    if _positive(row.get('scu_sell')):return row['scu_sell']
    return math.inf if row.get('status_sell') in (1,2,3,4,5,6) else 0


def _illegal_ok(rows,illegal):
    return illegal or not any(r.get('illegal') for r in rows)


def offers(goods,illegal):
    """(buy, sell): {terminal: {commodity: row}} for both sides."""
    buy={};sell={}
    for name,rows in goods.items():
        if not _illegal_ok(rows,illegal):continue
        for r in rows:
            if _buys(r):buy.setdefault(r['terminal_name'],{})[name]=r
            if _takes(r):sell.setdefault(r['terminal_name'],{})[name]=r
    return buy,sell


def load_for(source,target,capacity,budget,largest=None):
    """([(commodity, SCU, buy price, sell price)], profit): the best-earning goods first until the hold or money is full."""
    pairs=sorted(((target[n]['price_sell']-r['price_buy'],n,r,target[n]) for n,r in source.items()
                  if n in target and target[n]['price_sell']>r['price_buy']),key=lambda p:(-p[0],p[1]))
    load=[];profit=0.0;room=capacity;money=budget
    for margin,name,a,b in pairs:
        sizes=fitting(a,b,largest)
        if sizes is not None and not sizes:continue
        units=math.floor(min(room,a['scu_buy'],_takes(b),money/a['price_buy']))
        if units<=0 or (sizes and units<min(sizes)):continue
        load.append((name,units,a['price_buy'],b['price_sell']));profit+=units*margin
        room-=units;money-=units*a['price_buy']
        if room<1:break
    return load,profit


def _row(side,terminal):
    return next(iter(side[terminal].values()))


def _cargo(load):
    return ', '.join(f'{units} SCU of {name} (buy {buy:,.0f}, sell {sell:,.0f})' for name,units,buy,sell in load)


def best_mix(goods,names,capacity,budget,distances,speed,largest,illegal=False,limit=3):
    """[(profit an hour or None, profit, buy terminal, sell terminal, load, minutes)] for runs starting near names."""
    buy,sell=offers(goods,illegal);out=[]
    near=[(closeness(_row(buy,t),names),t) for t in buy]
    for tier,a in sorted((n for n in near if n[0] is not None),key=lambda n:(n[0],n[1]))[:40]:
        for b in sell:
            if a==b:continue
            load,profit=load_for(buy[a],sell[b],capacity,budget,largest)
            if not load:continue
            start=None if tier==0 else next((_row(buy,t) for k,t in near if k==0),None)
            took=None if tier and start is None else minutes(start,_row(buy,a),_row(sell,b),distances,speed)
            out.append((profit*60/took if took else None,profit,a,b,load,took,tier))
    out.sort(key=lambda r:(r[6],r[0] is None,-(r[0] or r[1])))
    return [r[:6] for r in out[:limit]]


def best_chain(goods,names,capacity,budget,distances,speed,largest,illegal=False,stops=3,width=6):
    """(profit, minutes or None, [(buy terminal, sell terminal, load, profit)]) for the best run of up to `stops` legs."""
    buy,sell=offers(goods,illegal)
    starts=[t for t in buy if closeness(_row(buy,t),names)==0] or [t for t in buy if closeness(_row(buy,t),names)==1]
    here=lambda t:(buy.get(t) or sell.get(t))
    best=None;beam=[(0.0,0.0,True,t,[],budget) for t in sorted(starts)[:12]]
    for _ in range(stops):
        grown=[]
        for profit,took,known,at,legs,money in beam:
            if at not in buy:continue
            used={at,*(leg[0] for leg in legs)}
            for b in sell:
                if b in used:continue
                load,gain=load_for(buy[at],sell[b],capacity,money,largest)
                if not load:continue
                flown=minutes(None,_row(buy,at),_row(sell,b),distances,speed)
                grown.append((profit+gain,took+(flown or 4*LOADING),known and flown is not None,b,legs+[(at,b,load,gain)],money+gain))
        if not grown:break
        grown.sort(key=lambda s:(-s[0]/s[1],-s[0],s[3]))
        beam=grown[:width]
        top=beam[0]
        if best is None or top[0]/top[1]>best[0]/best[1] or len(top[4])==2:best=top
    if best is None:return None
    profit,took,known,_,legs,_=best
    return profit,took if known else None,legs


def sell_split(rows,scu,names,illegal=True):
    """[(terminal, SCU, price, demand known, row)] filling the best prices first; what nobody wants is left out."""
    left=scu;out=[]
    for r in sorted((r for r in rows if _takes(r)),key=lambda r:(-r['price_sell'],closeness(r,names) if names and closeness(r,names) is not None else 9,r['terminal_name'])):
        units=math.floor(min(left,_takes(r)))
        if units<=0:continue
        out.append((r['terminal_name'],units,r['price_sell'],_positive(r.get('scu_sell')),r));left-=units
        if left<1:break
    return out


def _match(goods,name):
    want=name.casefold().strip()
    by={n.casefold():n for n in goods}
    return by.get(want) or by.get(want.rstrip('s')) or next((n for low,n in sorted(by.items()) if low.startswith(want)),None)


def history_lines(rows,side,commodity,terminal):
    points=sorted((r['date_added'],r[side]) for r in rows if isinstance(r,dict) and _positive(r.get(side)) and _positive(r.get('date_added')))
    if len(points)<2:return f'UEX has too few reports to show a trend for {commodity} at {terminal}.'
    prices=[p for _,p in points];days=max(1,(points[-1][0]-points[0][0])/86400)
    change=(prices[-1]/prices[0]-1)*100
    return (f'{commodity} at {terminal}, {side.split("_")[1]} price over {days:.0f} days from {len(points)} community reports: '
            f'first {prices[0]:,.0f}, latest {prices[-1]:,.0f} ({change:+.0f}%), low {min(prices):,.0f}, '
            f'middle {statistics.median(prices):,.0f}, high {max(prices):,.0f} aUEC per SCU. Past reports, not a forecast.')


def _history(kb,ask,goods,fetcher):
    name=_match(goods,ask['name'])
    if name is None:return f'I have no saved prices for {ask["name"]}.'
    rows=[r for r in goods[name] if r.get('id_terminal') and r.get('id_commodity')]
    if ask.get('place'):
        want=ask['place'].casefold()
        rows=[r for r in rows if any(want in str(r.get(f) or '').casefold() for f in ('terminal_name','city_name','space_station_name','outpost_name'))]
    selling=[r for r in rows if _positive(r.get('price_sell'))]
    row=max(selling,key=lambda r:r['price_sell']) if selling else next((r for r in rows if _positive(r.get('price_buy'))),None)
    if row is None:return f'I have no terminal for {name}'+(f' near {ask["place"]}' if ask.get('place') else '')+' yet. Let price sync run, then ask again.'
    if fetcher is None:
        from .market_all import fetch as fetcher
    try:points=fetcher(f'commodities_prices_history?id_commodity={int(row["id_commodity"])}&id_terminal={int(row["id_terminal"])}')
    except (OSError,ValueError):return 'UEX did not send the price history just now. Try again in a minute.'
    return history_lines(points if isinstance(points,list) else [],'price_sell' if selling else 'price_buy',name,row['terminal_name'])


def _boxes(units,largest):
    return ', '.join(f'{count} x {size} SCU' for count,size in usual_boxes(units,largest))


def _loading(ask,largest,hauls,kb):
    note=f' Your ship takes boxes up to {largest} SCU.' if largest else ' I do not know your ship\'s largest box, so check it fits.'
    if ask.get('scu'):return f'For {ask["scu"]} SCU ask for {_boxes(ask["scu"],largest)}.'+note
    from .hauling import load,order
    try:stops=load(hauls)
    except (OSError,ValueError):stops=[]
    if not stops:return 'Say how much, for example: loading plan for 96 SCU. With hauling contracts open I plan them stop by stop.'
    lines=['Loading plan, stop by stop. Put what comes off first nearest the ramp.']
    for n,(place,here) in enumerate(order(stops),1):
        parts=[f'{"load" if s["action"]=="pick" else "unload"} {s["cargo"]} as {_boxes(s["scu"],largest)}' for s in here]
        lines.append(f'{n}. {place}: '+'; '.join(parts)+'.')
    return '\n'.join(lines)+'\n'+note.strip()


def reply(kb,ask,values=None,*,spoken=False,now=None,marks=None,hauls=None,fetcher=None,private=False):
    """Plain-language answer. values: latest fresh telemetry ({} when not connected)."""
    values=values or {};now=time.time() if now is None else now;kind=ask['kind']
    try:
        if kind=='mark':
            if private:return 'Private mode is on, so I did not save that.'
            mark(ask['place'].title(),ask['note'],marks);return f'Marked {ask["place"].title()} as dangerous. I will say so when a trade run goes there.'
        if kind=='unmark':
            return f'Removed the warning for {ask["place"].title()}.' if unmark(ask['place'],marks) else f'I have no warning saved for {ask["place"].title()}.'
        marked=dangers(marks)
    except OSError:return 'I could not open your list of dangerous places just now.'
    if kind=='dangers':
        return 'Places you marked as dangerous: '+'; '.join(m['place']+(f' ({m["note"]})' if m['note'] else '') for m in marked)+'.' if marked else 'You have not marked any place as dangerous.'
    from .ship_catalog import by_class
    try:record=by_class(kb,values.get('ship_class'))
    except (OSError,ValueError):record=None
    speed,largest=ship_facts(record)
    if kind=='load':return _loading(ask,largest,hauls,kb)
    goods=_current(kb,now)
    if not goods:return 'I have no recent saved commodity prices. Turn on automatic knowledge sync in Diagnostics, or refresh with /market-cache.'
    if kind=='history':
        return 'Private mode is on, so I did not ask UEX.' if private else _history(kb,ask,goods,fetcher)
    live=values.get('location_names')
    live=[n for n in live if isinstance(n,str) and n.strip()][:8] if isinstance(live,tuple) else []
    if kind=='sell':
        name=_match(goods,ask['name'])
        if name is None:return f'I have no saved prices for {ask["name"]}.'
        picks=sell_split(goods[name],ask['scu'],live)
        if not picks:return f'No saved report shows a terminal buying {name}.'
        total=sum(u*p for _,u,p,_,_ in picks);sold=sum(u for _,u,_,_,_ in picks)
        lines=[f'Selling {ask["scu"]:g} SCU of {name}'+(' (illegal goods)' if goods[name][0].get('illegal') else '')+f', about {total:,.0f} aUEC:']
        lines+=[f'{n}. {t}: {u} SCU at {p:,.0f}'+('' if known else ' (demand not reported)')+'.' for n,(t,u,p,known,_) in enumerate(picks[:5],1)]
        if sold<ask['scu']:lines.append(f'No report shows a buyer for the other {ask["scu"]-sold:g} SCU.')
        lines+=warnings([p[4] for p in picks],marked)
        if spoken:return ' '.join(lines[:3]+lines[-1:] if len(lines)>4 else lines)
        return '\n'.join(lines+['Community reports. Check the price in game before you fly.'])
    names=levels(ask['place'].title()) if ask.get('place') else live
    if not names:return 'I do not know where you are yet. Connect game telemetry, or name the place: mixed load from Area18 with 96 SCU.'
    capacity=ask.get('scu') or ship_cargo(kb,values)
    if not capacity:return 'How much cargo? Say for example: mixed load from here with 96 SCU.'
    balance=values.get('actor_uec_balance')
    budget=ask.get('budget') or (float(balance) if type(balance) is int and balance>0 else NO_BUDGET)
    from .market_all import distances
    far=distances(kb);illegal=ask.get('illegal',False)
    if kind=='mix':
        picks=best_mix(goods,names,capacity,budget,far,speed,largest,illegal,1 if spoken else 3)
        if not picks:return f'I see no profitable load from {names[-1]} in the saved prices.'
        lines=[]
        for n,(rate,profit,a,b,load,took) in enumerate(picks,1):
            lines.append(f'{n}. Buy at {a}, sell at {b}: {_cargo(load)}. About {profit:,.0f} aUEC'+(f' in {took:.0f} minutes' if took else '')+'.')
        ends=[r for rows in goods.values() for r in rows if r['terminal_name'] in (picks[0][2],picks[0][3])]
        head=f'Best mixed load from {names[-1]} with {capacity:g} SCU:'
        return ('\n' if not spoken else ' ').join([head,*(lines if not spoken else [lines[0][3:]]),*warnings(ends,marked),'Check stock and prices in game.'])
    found=best_chain(goods,names,capacity,budget,far,speed,largest,illegal)
    if found is None:return f'I see no profitable run starting at {names[-1]} in the saved prices.'
    profit,took,legs=found
    lines=[f'Run from {names[-1]} with {capacity:g} SCU, {len(legs)} leg{"s" if len(legs)!=1 else ""}, about {profit:,.0f} aUEC'+(f' in {took:.0f} minutes' if took else '')+':']
    lines+=[f'{n}. Buy at {a}: {_cargo(load)}. Sell at {b} (+{gain:,.0f}).' for n,(a,b,load,gain) in enumerate(legs,1)]
    ends=[r for rows in goods.values() for r in rows if r['terminal_name'] in {t for leg in legs for t in leg[:2]}]
    lines+=warnings(ends,marked)
    return (' ' if spoken else '\n').join(lines+['Community reports; prices can move before you get there.'])
