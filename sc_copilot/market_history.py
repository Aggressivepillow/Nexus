"""Historical UEX observations, never live prices or predictions."""
import math
import time
import statistics
from datetime import datetime,timezone

MAX_ROWS=100000
RETENTION=90*86400

def tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS market_history (
        commodity TEXT NOT NULL COLLATE NOCASE, terminal TEXT NOT NULL COLLATE NOCASE,
        version TEXT NOT NULL, observed REAL NOT NULL, received REAL NOT NULL,
        buy REAL, sell REAL, conflict INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(commodity,terminal,version,observed))""")

def positive(v):
    return v if type(v) in (float,int) and math.isfinite(v) and 0<v<=1e12 else None

def record(db,commodity,rows,received):
    """Caller owns transaction. Repeated unchanged source observations are not new samples."""
    tables(db)
    cutoff=received-RETENTION
    for row in rows:
        stamp=row.get('date_modified')
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or not max(0,cutoff)<=stamp<=received or stamp<=0:continue
        buy,sell=positive(row.get('price_buy')),positive(row.get('price_sell'))
        if buy is None and sell is None:continue
        terminal,version=row['terminal_name'],row['game_version']
        db.execute("""INSERT INTO market_history(commodity,terminal,version,observed,received,buy,sell)
            VALUES (?,?,?,?,?,?,?) ON CONFLICT(commodity,terminal,version,observed) DO UPDATE SET
            conflict=CASE WHEN market_history.buy IS excluded.buy AND market_history.sell IS excluded.sell
            THEN market_history.conflict ELSE 1 END""",(commodity,terminal,version,stamp,received,buy,sell))
    db.execute('DELETE FROM market_history WHERE observed<?',(cutoff,))
    count=db.execute('SELECT count(*) FROM market_history').fetchone()[0]
    if count>MAX_ROWS:
        db.execute('DELETE FROM market_history WHERE rowid IN (SELECT rowid FROM market_history ORDER BY observed,rowid LIMIT ?)',(count-MAX_ROWS,))

def trend(kb,commodity,version,terminal,side,days,*,now=None):
    from .operations import label
    commodity,version,terminal=map(label,(commodity,version,terminal))
    if version.casefold()=='unknown' or side not in ('buy','sell'):raise ValueError('Exact patch and buy/sell side required.')
    if type(days) not in (int,float) or not math.isfinite(days) or not 1<=days<=90:raise ValueError('History window must be 1–90 days.')
    now=time.time() if now is None else now
    if type(now) not in (int,float) or not math.isfinite(now) or now<=0:raise ValueError('Invalid time.')
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_history'").fetchone():return 'No historical market observations recorded.'
        rows=db.execute(f"""SELECT observed,{side},conflict FROM market_history
            WHERE commodity=? AND terminal=? AND version=? AND observed>=? AND observed<=?
            ORDER BY observed""",(commodity,terminal,version,now-days*86400,now)).fetchall()
    usable=[(t,p) for t,p,c in rows if not c and positive(p) is not None]
    lines=[f'{commodity} | {terminal} | {version} | {side}: historical community observations, not live prices.',
           f'{len(usable)} distinct usable source timestamps; {sum(bool(c) for _,_,c in rows)} conflicting observations excluded.']
    if not usable:return '\n'.join(lines+['No usable observations in the requested window.'])
    first,last=usable[0],usable[-1]
    prices=[p for _,p in usable]
    def stamp(t):return datetime.fromtimestamp(t,timezone.utc).isoformat(timespec='minutes')
    lines += [f'First {first[1]:,.2f} aUEC/SCU at {stamp(first[0])}; latest {last[1]:,.2f} at {stamp(last[0])}.',
              f'Min {min(prices):,.2f}; median {statistics.median(prices):,.2f}; max {max(prices):,.2f} aUEC/SCU.']
    if len(usable)>1:lines.append(f'Observed endpoint change: {(last[1]/first[1]-1)*100:+.2f}%.')
    else:lines.append('Insufficient distinct timestamps to calculate a change.')
    return '\n'.join(lines+['Irregular source observations, not a continuous market series or forecast.'])

def clear(kb):
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_history'").fetchone():db.execute('DELETE FROM market_history')
    return 'Historical market observations cleared; current cache retained.'
