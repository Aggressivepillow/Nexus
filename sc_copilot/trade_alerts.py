"""Opt-in advisory alerts based exclusively on validated local market estimates."""
import math
from .trade_shortlist import ranked_candidates

COOLDOWN=1800
MAX_SEEN=512
MAX_NOTICES=3

def validate(patch,capacity,budget,fees,age,minimum):
    if not isinstance(patch,str) or not patch.strip() or len(patch)>120 or patch.strip().casefold()=='unknown':
        raise ValueError('Enter an exact known game patch.')
    if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1e12 for v in (capacity,budget,fees,age,minimum)):
        raise ValueError('Invalid numeric alert setting.')
    if capacity<=0 or fees>budget or not 1<=age<=1440 or minimum<=0:
        raise ValueError('Invalid capacity, fees, source age or minimum profit.')
    return patch.strip(),capacity,budget,fees,age,minimum

def scan(kb,config,*,now=None):
    patch,capacity,budget,fees,age,minimum=validate(*config)
    ranked,_,_,_,_=ranked_candidates(kb,patch,capacity,budget,fees,age,now=now)
    return [row for row in ranked if row[0]>=minimum]

def admit(rows,seen,now):
    """Return up to three new notices; suppress an admitted route for 30 minutes."""
    if type(now) not in (float,int) or not math.isfinite(now):
        raise ValueError('Invalid monotonic time.')
    retained={k:t for k,t in seen.items() if 0<=now-t<COOLDOWN}
    notices=[]
    for net,commodity,buy,sell,units,buy_age,sell_age in rows:
        key=(commodity.casefold(),buy.casefold(),sell.casefold())
        if key in retained or len(retained)>=MAX_SEEN:continue
        notices.append(f'{commodity}: {buy} → {sell}, {units} SCU; estimated net {net:,.2f} aUEC; source ages: buy {buy_age}, sell {sell_age}.')
        retained[key]=now
        if len(notices)>=MAX_NOTICES:break
    return notices,retained
