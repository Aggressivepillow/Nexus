"""Explicitly selected public market queries. Retrieval time is not quote time."""
import time
from .operations import label
from .community_cache import save_quotes

MAX_COMMODITIES=8


def selection(text):
    if not isinstance(text,str) or len(text)>1000:raise ValueError('Invalid commodity selection.')
    names=[label(name.strip(),100) for name in text.split(',')]
    if not 1<=len(names)<=MAX_COMMODITIES or len({n.casefold() for n in names})!=len(names):
        raise ValueError('Choose 1–8 distinct commodity names.')
    return tuple(names)


def refresh(kb,names,*,fetcher=None,pause=.5):
    from .market import fetch_prices
    fetcher=fetcher or fetch_prices
    names=selection(names)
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
        except (OSError,ValueError) as exc:
            lines.append(commodity+': refresh failed ('+type(exc).__name__+'); prior cache retained.')
    return '\n'.join(lines+[f'{successful}/{len(names)} commodities refreshed. Retrieval TTL 60 minutes; report age and patch still require verification.'])
