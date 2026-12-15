"""Explicitly selected public market queries. Retrieval time is not quote time."""
import time
from .operations import label
from .community_cache import save_quotes,CACHE_LIMIT

MAX_COMMODITIES=8


def selection(text):
    if not isinstance(text,str) or len(text)>1000:raise ValueError('Invalid commodity selection.')
    names=[label(name.strip()) for name in text.split(',')]
    if not 1<=len(names)<=MAX_COMMODITIES or len({n.casefold() for n in names})!=len(names):
        raise ValueError('Choose 1–8 distinct commodity names.')
    return tuple(names)


def refresh(kb,names,*,fetcher=None,pause=.5):
    from .market import fetch_prices
    from .provider_retry import RetryBudget,RateLimited
    retry=RetryBudget()
    fetcher=fetcher or (lambda name:fetch_prices(name,retry=retry))
    names=selection(names) if isinstance(names,str) else validate_names(names,MAX_COMMODITIES)
    lines=['UEX market refresh: community reports, not confirmed live server prices.']
    successful=0
    for i,commodity in enumerate(names):
        if i and pause:time.sleep(pause)
        try:
            # Capture start time, not completion time, to avoid overwriting a
            # newer request that completed while this request was in progress.
            started=time.time()
            rows=fetcher(commodity)
            report=save_quotes(kb,commodity,rows,now=started)
            successful+=1
            lines.append(commodity+': '+report)
        except RateLimited:
            lines.append(commodity+': provider rate limited; prior cache retained; remaining requests deferred.')
            break
        except (OSError,ValueError) as exc:
            lines.append(commodity+': refresh failed ('+type(exc).__name__+'); prior cache retained.')
    return '\n'.join(lines+[f'{successful}/{len(names)} commodities refreshed. Retrieval TTL 60 minutes; report age and patch still require verification.'])


def validate_names(names,limit):
    if not isinstance(names,(list,tuple)) or not 1<=len(names)<=limit:
        raise ValueError(f'Choose 1–{limit} commodity names.')
    if any(not isinstance(name,str) for name in names):raise ValueError('Invalid commodity name.')
    clean=tuple(label(name) for name in names)
    if len({n.casefold() for n in clean})!=len(clean):raise ValueError('Duplicate commodity names.')
    return clean


def discover_catalog(kb):
    """Read only dedicated commodity catalogs; never infer from lore or inventory."""
    with kb.connect() as db:
        rows=db.execute("SELECT DISTINCT name FROM records WHERE category IN ('commodities','commodities_index','commodities_details') ORDER BY name COLLATE NOCASE,name LIMIT 10001").fetchall()
    if len(rows)>10000:raise ValueError('Commodity catalog exceeds inspection limit.')
    unique={}
    for name, in rows:
        if not isinstance(name,str) or name.strip().casefold() in ('','unknown','unnamed'):continue
        try:name=label(name)
        except ValueError:continue
        unique.setdefault(name.casefold(),name)
    if not unique:raise ValueError('No commodity catalog found. Import or refresh commodity metadata first.')
    if len(unique)>CACHE_LIMIT:raise ValueError('Catalog exceeds local cache limit; choose a smaller manual selection.')
    return tuple(unique.values())


def rotate(names,cursor):
    """Advance after each admitted batch, including failures, so failures cannot starve later names."""
    names=validate_names(names,CACHE_LIMIT)
    if type(cursor) is not int or not 0<=cursor<len(names):raise ValueError('Invalid catalog rotation cursor.')
    end=min(cursor+MAX_COMMODITIES,len(names))
    return names[cursor:end],end%len(names)
