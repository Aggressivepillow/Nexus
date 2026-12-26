"""Explicit local cache for reported UEX commodity observations; never a live guarantee."""
import json
import time
import math
import re
from .gameplay import numeric
from .mission_tools import spread
from .operations import label,number

TTL=3600
CACHE_LIMIT=512
HELP='/market-cache commodity (internet); /cached-spread commodity | exact patch | capacity | budget | fees; /market-cache-status; /market-cache-clear'


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS market_cache (commodity TEXT PRIMARY KEY COLLATE NOCASE, fetched REAL NOT NULL, body TEXT NOT NULL)')


def save_quotes(kb,commodity,rows,now=None):
    commodity=label(commodity);now=time.time() if now is None else now
    if type(now) not in (int,float) or not math.isfinite(now) or now<=0:raise ValueError('Invalid retrieval timestamp.')
    if not isinstance(rows,list) or not 1<=len(rows)<=500:raise ValueError('Expected 1–500 commodity reports.')
    allowed=('commodity_name','terminal_name','game_version','price_buy','price_sell','scu_buy','scu_sell','date_modified')
    places=('star_system_name','planet_name','orbit_name','moon_name','space_station_name','outpost_name','city_name')
    normalized=[]
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('commodity_name'),str) or r['commodity_name'].casefold()!=commodity.casefold():continue
        if not isinstance(r.get('terminal_name'),str) or not isinstance(r.get('game_version'),str) or r['game_version'].strip().casefold() in ('','unknown'):continue
        entry={k:r.get(k) for k in allowed};entry['terminal_name']=label(entry['terminal_name']);entry['game_version']=label(entry['game_version'])
        for field in allowed[3:]:
            v=entry[field]
            if not numeric(v) or v<0:entry[field]=None
        # Extra facts from the full download (market_all.py); absent from single lookups.
        if r.get('illegal') is True:entry['illegal']=True
        for field in ('status_sell','id_orbit','id_star_system','id_commodity','id_terminal'):
            v=r.get(field)
            if type(v) is int and 0<v<1e9:entry[field]=v
        boxes=r.get('container_sizes')
        if isinstance(boxes,str) and len(boxes)<=40 and re.fullmatch(r'\d{1,2}(,\d{1,2})*',boxes):entry['container_sizes']=boxes
        for field in places:
            # Optional UEX location names; kept only when clean so the trade-from-here filter can match them.
            v=r.get(field)
            if isinstance(v,str) and 1<=len(v.strip())<=100 and not any(ord(c)<32 for c in v):entry[field]=v.strip()
        normalized.append(entry)
    if not normalized:raise ValueError('No matching versioned commodity reports; prior cache retained.')
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE');tables(db)
        if not db.execute('SELECT 1 FROM market_cache WHERE commodity=?',(commodity,)).fetchone() and db.execute('SELECT count(*) FROM market_cache').fetchone()[0]>=CACHE_LIMIT:raise ValueError('Cache limit reached; clear first.')
        existing=db.execute('SELECT fetched FROM market_cache WHERE commodity=?',(commodity,)).fetchone()
        if existing and existing[0]>now:raise ValueError('Newer cache already exists; prior cache retained.')
        db.execute('INSERT OR REPLACE INTO market_cache VALUES (?,?,?)',(commodity,now,json.dumps(normalized,allow_nan=False)))
        from .market_history import record
        record(db,commodity,normalized,now)
    return f'Saved {len(normalized)} UEX reported quotes locally. Cache expires for estimates in 60 minutes; report timestamps may be older.'


def command(kb,verb,args):
    if verb=='/market-history':
        if len(args)!=5:raise ValueError('Use /market-history commodity | exact patch | terminal | buy/sell | days.')
        from .market_history import trend
        return trend(kb,*args[:4],number(args[4],1,90))
    if verb=='/market-history-clear':
        if args:raise ValueError('Use /market-history-clear without arguments.')
        from .market_history import clear
        return clear(kb)
    if verb=='/cached-trade-shortlist':
        if len(args)!=5:raise ValueError('Use /cached-trade-shortlist exact patch | capacity | budget | fees | maximum source age minutes.')
        from .trade_shortlist import shortlist
        return shortlist(kb,args[0],*[number(v,0,1e12) for v in args[1:]])
    if verb=='/market-cache' and len(args)==1:
        from .market import fetch_prices
        try:return save_quotes(kb,args[0],fetch_prices(args[0]))
        except (OSError,ValueError) as e:return f'UEX cache refresh failed ({type(e).__name__}); prior cache retained.'
    if verb=='/market-cache-status' and not args:
        with kb.connect() as db:tables(db); rows=db.execute('SELECT commodity,fetched FROM market_cache ORDER BY commodity').fetchall()
        return 'Local market cache; not live:\n'+('\n'.join(f'{c}: {max(0,(time.time()-t)/60):.1f} min since retrieval'+(' (expired)' if time.time()-t>TTL else '') for c,t in rows) or 'No cache.')
    if verb=='/market-cache-clear' and not args:
        with kb.connect() as db:tables(db);db.execute('DELETE FROM market_cache')
        return 'Local market cache cleared.'
    if verb=='/cached-spread' and len(args)==5:
        commodity,patch=args[:2]; cap,budget,fees=[number(v,0,1e12) for v in args[2:]]
        if fees>budget:raise ValueError('Fees exceed budget.')
        with kb.connect() as db:tables(db); row=db.execute('SELECT fetched,body FROM market_cache WHERE commodity=?',(commodity,)).fetchone()
        if not row or not 0<=time.time()-row[0]<=TTL:return 'No unexpired cached reports; use explicit /market-cache lookup or manually verified quotes.'
        return 'Offline cached reports, not live. Age since retrieval: '+f'{(time.time()-row[0])/60:.1f} min. Source observations may be older.\n'+spread(json.loads(row[1]),commodity,patch,cap,budget,fees)
    return None
