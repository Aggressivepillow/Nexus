"""Every UEX commodity price in one go, with the facts trade answers need (owner request 2026-12-26).

Four public lists, no account: the prices, the commodities (which are illegal), the terminals (where they are) and the
live game version. Once a week the distances between orbits too. Saved per commodity in market_cache like the single
lookups. Reports stay community reports: each keeps its own date.
"""
import json
import time
import urllib.request

from .community_cache import save_quotes

BASE='https://api.uexcorp.uk/2.0/'
LIMIT=8*1024*1024
AGE=7*86400                  # orbit distances are read again after a week
PLACES=('star_system_name','planet_name','orbit_name','moon_name','space_station_name','outpost_name','city_name')


def fetch(part,*,opener=None,retry=None):
    """The 'data' of one UEX list. OSError or ValueError when it can't be read."""
    from .core import NoRedirect,strict_small_json
    from .provider_retry import RetryBudget
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    request=urllib.request.Request(BASE+part,headers={'Accept':'application/json','User-Agent':'SC-CoPilot/0.2'})
    raw=(retry or RetryBudget()).read(opener,request,timeout=20,limit=LIMIT)
    if len(raw)>LIMIT:raise ValueError('Market response too large.')
    data=strict_small_json(raw.decode('utf-8'),max_depth=32)
    if not isinstance(data,dict) or data.get('status')!='ok' or 'data' not in data:raise ValueError('Unexpected market response.')
    return data['data']


def _rows(value,limit=20000):
    if not isinstance(value,list):raise ValueError('Unexpected market response.')
    return [r for r in value[:limit] if isinstance(r,dict)]


def joined(prices,commodities,terminals,version):
    """{commodity name: rows} with location names, the illegal flag and the version on each. Pure."""
    goods={r.get('id'):r for r in commodities}
    spots={r.get('id'):r for r in terminals}
    out={}
    for r in prices:
        name=r.get('commodity_name');good=goods.get(r.get('id_commodity'),{});spot=spots.get(r.get('id_terminal'),{})
        if not isinstance(name,str) or not name.strip():continue
        row={**r,'game_version':version,'illegal':good.get('is_illegal')==1,
             'id_orbit':spot.get('id_orbit'),'id_star_system':spot.get('id_star_system')}
        for field in PLACES:row[field]=spot.get(field)
        out.setdefault(name,[]).append(row)
    return out


def distance_tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS orbit_distances (origin INTEGER, destination INTEGER, gm REAL NOT NULL, fetched REAL NOT NULL, PRIMARY KEY(origin,destination))')


def distances(kb):
    """{(orbit id, orbit id): gigametres} as saved, both ways."""
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='orbit_distances'").fetchone():return {}
        rows=db.execute('SELECT origin,destination,gm FROM orbit_distances LIMIT 100000').fetchall()
    found={(a,b):g for a,b,g in rows}
    for a,b,g in rows:found.setdefault((b,a),g)
    return found


def refresh_distances(kb,systems,*,fetcher=fetch,now=None):
    now=time.time() if now is None else now
    with kb.connect() as db:
        distance_tables(db)
        newest=db.execute('SELECT max(fetched) FROM orbit_distances').fetchone()[0]
    if newest and now-newest<AGE:return ''
    found=[]
    for system in sorted(systems)[:8]:
        for r in _rows(fetcher(f'orbits_distances?id_star_system={system:d}')):
            a,b=r.get('id_orbit_origin'),r.get('id_orbit_destination')
            try:gm=float(r.get('distance'))
            except (TypeError,ValueError):continue
            if type(a) is int and type(b) is int and 0<gm<=1e6:found.append((a,b,gm,now))
    if not found:return 'No orbit distances were reported; travel times stay unknown.'
    with kb.connect() as db:db.executemany('INSERT OR REPLACE INTO orbit_distances VALUES (?,?,?,?)',found)
    return f'Orbit distances saved: {len(found)}.'


def refresh(kb,*,fetcher=None,now=None):
    """Download and save every commodity. The report ends like the old batch refresh so the sync reads it the same way."""
    from .provider_retry import RateLimited,RetryBudget
    if fetcher is None:
        retry=RetryBudget();fetcher=lambda part:fetch(part,retry=retry)
    started=time.time() if now is None else now
    try:
        game=fetcher('game_versions')
        version=game.get('live') if isinstance(game,dict) else None
        if not isinstance(version,str) or not version.strip():raise ValueError('No live game version.')
        terminals=_rows(fetcher('terminals'))
        grouped=joined(_rows(fetcher('commodities_prices_all')),_rows(fetcher('commodities')),terminals,version.strip())
    except RateLimited:return 'UEX market refresh: provider rate limited; prior cache retained.'
    except (OSError,ValueError) as exc:return f'UEX market refresh: refresh failed ({type(exc).__name__}); prior cache retained.'
    saved=0
    for name,rows in sorted(grouped.items())[:512]:
        try:save_quotes(kb,name,rows[:500],now=started);saved+=1
        except (OSError,ValueError):continue
    lines=['UEX market refresh: community reports, not confirmed live server prices.',
           f'{saved}/{len(grouped)} commodities refreshed. Retrieval TTL 60 minutes; report age and patch still require verification.']
    systems={r.get('id_star_system') for r in terminals if type(r.get('id_star_system')) is int and r['id_star_system']>0}
    try:note=refresh_distances(kb,systems,fetcher=fetcher,now=started)
    except (OSError,ValueError):note='Orbit distances were not available; the saved ones are kept.'
    return '\n'.join(lines+([note] if note else []))
