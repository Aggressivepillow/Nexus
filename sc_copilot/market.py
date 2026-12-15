"""Explicit opt-in community market lookup (no token required for this endpoint)."""
import json
import urllib.request
from urllib.parse import urlencode
from datetime import datetime, timezone
from .gameplay import numeric

URL = 'https://api.uexcorp.uk/2.0/commodities_prices'


def format_prices(rows, commodity):
    matches = [r for r in rows if isinstance(r,dict) and str(r.get('commodity_name','')).casefold()==commodity.casefold() and r.get('terminal_name')]
    if not matches:
        return 'No matching community price reports. Check the commodity name.'
    lines = ['UEX community-reported prices per SCU; not guaranteed live server prices.']
    for label, field, reverse in [('Buy from terminal','price_buy',False),('Sell to terminal','price_sell',True)]:
        valid=[r for r in matches if numeric(r.get(field)) and r[field]>0]
        lines.append(label+':')
        for r in sorted(valid,key=lambda r:r[field],reverse=reverse)[:5]:
            stamp=r.get('date_modified')
            try: date=datetime.fromtimestamp(stamp,timezone.utc).isoformat() if numeric(stamp) and stamp>0 else 'unknown'
            except (ValueError,OverflowError,OSError): date='unknown'
            lines.append(f"{r['terminal_name']}: {r[field]} aUEC | patch {r.get('game_version') or 'unknown'} | updated {date}")
        if not valid: lines.append('No positive reported price.')
    return '\n'.join(lines+['Check stock, demand, legality, route feasibility and patch before trading. Source: https://uexcorp.space/'])


def fetch_prices(commodity,*,retry=None):
    if not commodity.strip() or len(commodity)>100:
        raise ValueError('Enter a commodity name of 1–100 characters.')
    request=urllib.request.Request(URL+'?'+urlencode({'commodity_name':commodity}),headers={'Accept':'application/json','User-Agent':'SC-CoPilot/0.2'})
    from .core import NoRedirect,strict_small_json
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    from .provider_retry import RetryBudget
    raw=(retry or RetryBudget()).read(opener,request,timeout=15,limit=8*1024*1024)
    if len(raw)>8*1024*1024: raise ValueError('Market response too large.')
    payload=strict_small_json(raw.decode('utf-8'),max_depth=32)
    if not isinstance(payload,dict) or payload.get('status') not in ('ok','success',1) or not isinstance(payload.get('data'),list):
        raise ValueError('Unexpected market response.')
    return payload['data']


def prices(commodity):
    try: return format_prices(fetch_prices(commodity),commodity)
    except (OSError,ValueError) as exc:
        return f'UEX unavailable ({type(exc).__name__}); no live prices provided. Use /trade with manually verified quotes.'
