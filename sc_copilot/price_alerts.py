"""Local historical price-change notices; no requests or price predictions."""
import math
import time
from .market_history import positive,MAX_ROWS

MAX_NOTICES=3
MAX_SEEN=512

def validate(patch,threshold,age):
    if not isinstance(patch,str) or not patch.strip() or len(patch)>120 or patch.strip().casefold()=='unknown':raise ValueError('Enter an exact known game patch.')
    if type(threshold) not in (int,float) or not math.isfinite(threshold) or not 0.1<=threshold<=1000:raise ValueError('Price change threshold must be 0.1–1000 percent.')
    if type(age) not in (int,float) or not math.isfinite(age) or not 1<=age<=1440:raise ValueError('Source age limit must be 1–1440 minutes.')
    return patch.strip(),threshold,age

def scan(kb,config,*,now=None):
    patch,threshold,age=validate(*config)
    now=time.time() if now is None else now
    if type(now) not in (int,float) or not math.isfinite(now) or now<=0:raise ValueError('Invalid clock.')
    cutoff=now-age*60
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_history'").fetchone():return []
        # Do not skip a conflicting or unavailable latest observation to manufacture a change.
        rows=db.execute("""SELECT commodity,terminal,observed,buy,sell,conflict FROM market_history
            WHERE version=? AND observed BETWEEN ? AND ?
            ORDER BY commodity COLLATE NOCASE,terminal COLLATE NOCASE,observed DESC LIMIT ?""",(patch,cutoff,now,MAX_ROWS+1)).fetchall()
    if len(rows)>MAX_ROWS:raise ValueError('Market history exceeds supported inspection limit.')
    pairs={}
    for commodity,terminal,stamp,buy,sell,conflict in rows:
        key=(commodity.casefold(),terminal.casefold())
        pair=pairs.setdefault(key,[])
        if len(pair)<2:pair.append((commodity,terminal,stamp,buy,sell,conflict))
    result=[]
    for pair in pairs.values():
        if len(pair)!=2:continue
        latest,prior=pair
        if latest[5] or prior[5] or latest[2]<=prior[2]:continue
        for side,index in [('buy',3),('sell',4)]:
            a,b=positive(prior[index]),positive(latest[index])
            if a is None or b is None:continue
            change=(b/a-1)*100
            if math.isfinite(change) and abs(change)>=threshold:
                result.append((abs(change),latest[0],latest[1],side,latest[2],prior[2],a,b,change))
    result.sort(key=lambda r:(-r[0],r[1].casefold(),r[2].casefold(),r[3]))
    return result[:MAX_SEEN]

def admit(rows,seen,now,age):
    if not math.isfinite(now):raise ValueError('Invalid clock.')
    retained={key for key in seen if 0<=now-key[-1]<=age*60}
    notices=[]
    for _,commodity,terminal,side,stamp,prior,before,after,change in rows:
        if not 0<=now-stamp<=age*60 or not 0<=now-prior<=age*60:continue
        key=(commodity.casefold(),terminal.casefold(),side,stamp)
        if key in retained or len(retained)>=MAX_SEEN:continue
        notices.append(f'{commodity} | {terminal} | {side}: {before:,.2f} → {after:,.2f} aUEC/SCU ({change:+.2f}%) across two source observations.')
        retained.add(key)
        if len(notices)>=MAX_NOTICES:break
    return notices,retained
