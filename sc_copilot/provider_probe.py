"""One-page schema checks, never import records or claim upstream completeness."""
import urllib.request
from urllib.parse import urlencode
from .core import NoRedirect,strict_small_json
from .reconciliation import validate_scope

MAX_BYTES=4*1024*1024


def probe(category,version,*,opener=None):
    validate_scope(category,version)
    endpoint='vehicles' if category=='ships' else 'items' if category.startswith('items_') else category
    params={'version':version,'page[number]':1,'page[size]':1}
    if category=='ships':params['include']='ports,hardpoints'
    elif category=='missions':params['filter[grouped]']='false'
    elif category.startswith('items_'):params['filter[type]']=category[6:]
    request=urllib.request.Request('https://api.star-citizen.wiki/api/'+endpoint+'?'+urlencode(params),
                                   headers={'Accept':'application/json','User-Agent':'SC-CoPilot/preview'})
    opener=opener or urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    with opener.open(request,timeout=15) as response:raw=response.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('Provider probe exceeds size limit.')
    obj=strict_small_json(raw.decode('utf-8'),max_depth=64)
    if not isinstance(obj,dict) or not isinstance(obj.get('meta'),dict) or not isinstance(obj.get('data'),list):
        raise ValueError('Unexpected provider envelope.')
    meta=obj['meta'];total=meta.get('total');pages=meta.get('last_page')
    if type(total) is not int or not 0<=total<=10**7 or type(pages) is not int or not 1<=pages<=10**7 or type(meta.get('current_page')) is not int or meta['current_page']!=1:
        raise ValueError('Invalid provider pagination.')
    rows=obj['data']
    if total==0:
        if rows:raise ValueError('Provider count mismatch.')
        return {'category':category,'version':version,'status':'empty response; no acquisition recommended','reported_total':0}
    if len(rows)!=1:raise ValueError('Expected exactly one sampled record.')
    r=rows[0]
    if not isinstance(r,dict) or not isinstance(r.get('uuid'),str) or not r['uuid'].strip() or not isinstance(r.get('name') or r.get('title'),str) or not (r.get('name') or r.get('title')).strip():
        raise ValueError('Sample missing expected identity.')
    from .wiki_refresh import matches_version
    if not matches_version(r,version):raise ValueError('Sample version mismatch.')
    if category=='ships' and not isinstance(r.get('ports'),list):raise ValueError('Sample missing required ports.')
    if category.startswith('items_') and r.get('type')!=category[6:]:raise ValueError('Sample type mismatch.')
    return {'category':category,'version':version,'status':'one sampled record matched expected schema',
            'reported_total':total,'sample_fields':sorted(r)[:80],
            'scope':'Single page only; reported counts do not prove completeness, accuracy, availability or redistribution rights. No data imported.'}
