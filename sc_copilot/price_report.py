"""Sending a price you saw at a terminal back to UEX (owner request 2026-12-26).

Needs the player's own UEX account: an app token and their secret key, kept encrypted with Windows DPAPI. One report,
only when the player presses Send and agrees. Never in private mode, never automatic. Not tried against UEX.
"""
import json
import os
import urllib.request
from pathlib import Path

from .market_all import BASE

LIMIT=65536


def key_path(data):
    return Path(data)/'uex-keys.dpapi'


def save_keys(data,token,secret):
    from .passphrase_store import protect
    for value in (token,secret):
        if not isinstance(value,str) or not 8<=len(value)<=200 or not value.isascii() or any(c.isspace() for c in value):
            raise ValueError('Both keys are needed, as UEX shows them.')
    path=key_path(data);path.parent.mkdir(parents=True,exist_ok=True)
    part=path.with_name(path.name+'.partial')
    try:
        part.write_bytes(protect(json.dumps([token,secret]).encode('utf-8')));os.replace(part,path)
    finally:part.unlink(missing_ok=True)


def load_keys(data):
    """(token, secret) or None."""
    from .passphrase_store import unprotect
    path=key_path(data)
    try:
        if not path.is_file() or path.stat().st_size>4096:return None
        value=json.loads(unprotect(path.read_bytes()).decode('utf-8'))
    except (OSError,ValueError):return None
    return tuple(value) if isinstance(value,list) and len(value)==2 and all(isinstance(v,str) for v in value) else None


def report(id_terminal,id_commodity,side,price,scu,status):
    """The body UEX documents for one commodity report. ValueError for anything out of range. Pure."""
    if side not in ('buy','sell'):raise ValueError('Choose buy or sell.')
    if any(type(v) is not int or v<=0 for v in (id_terminal,id_commodity)):raise ValueError('Pick a commodity and terminal from the saved prices.')
    if type(price) not in (int,float) or not 0<price<=1e8:raise ValueError('Price per SCU must be above zero.')
    if type(scu) is not int or not 0<=scu<=1e6:raise ValueError('SCU must be 0 or more.')
    if type(status) is not int or not 1<=status<=7:raise ValueError('Stock level is 1 (empty) to 7 (full).')
    return {'id_terminal':id_terminal,'type':'commodity','is_production':1,
            'prices':[{'id_commodity':id_commodity,f'price_{side}':price,f'scu_{side}':scu,f'status_{side}':status}]}


def send(body,keys,*,opener=None,private=False):
    """One POST. Returns a sentence about what happened; never retries, so a report is never sent twice."""
    if private:return 'Private mode is on, so nothing was sent.'
    if not keys:return 'Save your UEX keys first.'
    from .core import NoRedirect,strict_small_json
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    request=urllib.request.Request(BASE+'data_submit',data=json.dumps(body).encode('utf-8'),method='POST',
        headers={'Content-Type':'application/json','Accept':'application/json','User-Agent':'SC-CoPilot/0.2',
                 'Authorization':'Bearer '+keys[0],'secret-key':keys[1]})
    try:
        with opener.open(request,timeout=20) as response:raw=response.read(LIMIT+1)
    except urllib.error.HTTPError as exc:
        try:raw=exc.read(LIMIT+1)
        except OSError:return f'UEX refused the report (HTTP {exc.code}).'
    except OSError:return 'I could not reach UEX. The report may not have arrived; check your UEX page before sending again.'
    try:data=strict_small_json(raw[:LIMIT].decode('utf-8'),max_depth=16)
    except ValueError:return 'UEX sent an answer I could not read. Check your UEX page before sending again.'
    status=data.get('status') if isinstance(data,dict) else None
    if status=='ok':return 'UEX accepted your report. Thank you.'
    reason=status if isinstance(status,str) and status.replace('_','').isalnum() and len(status)<=60 else 'unknown reason'
    return f'UEX refused the report: {reason.replace("_"," ")}.'


def choices(kb):
    """{(commodity, terminal): (id_commodity, id_terminal)} from the saved prices."""
    import time
    from .trade_here import cached
    records,_=cached(kb,time.time(),30*86400)
    out={}
    for name,_,rows in records or ():
        for r in rows:
            if isinstance(r,dict) and r.get('id_commodity') and r.get('id_terminal') and r.get('terminal_name'):
                out[name,r['terminal_name']]=(r['id_commodity'],r['id_terminal'])
    return out
