"""Read-only item shop relationship review from exact tagged snapshots."""
import json
from .exploration import patch,label
from .wiki_refresh import matches_version
from .location_intelligence import name
MAX_BYTES=32*1024*1024

def report(kb,version,item):
    version=patch(version);item=label(item)
    candidates=[];size=0
    from .exact_index import exact_filter
    extra,params=exact_filter(name=item)
    with kb.connect() as db:
        for category,title,body,source in db.execute("SELECT category,name,body,source FROM records WHERE category GLOB 'items_*' AND version=? AND lower(name)=lower(?)"+extra+" ORDER BY rowid LIMIT 101",(version,item,*params)):
            size+=len(body.encode('utf-8'))
            if size>MAX_BYTES:raise ValueError('Item lookup exceeds review limit.')
            row=json.loads(body)
            if isinstance(row,dict) and matches_version(row,version):candidates.append((category,title,row,source))
    if len(candidates)!=1:return 'Item absent or ambiguous in exact tagged snapshot; choose a unique item name and patch.'
    category,title,row,source=candidates[0]
    lines=[f'{title} [{version}] | {category} | source: {source[:180]}']
    shops=row.get('shops')
    if not isinstance(shops,list):
        lines.append('Shop relationship data unavailable; acquire an item snapshot with shop relationships.')
    else:
        entries=set()
        for shop in shops[:500]:
            if not isinstance(shop,dict):continue
            title=name(shop.get('shop')) or name(shop.get('name'))
            location=name(shop.get('location'))
            if title:entries.add((title,location))
        for title,location in sorted(entries)[:40]:
            lines.append(f'{title} | recorded location: {location or "unknown"}')
        if not entries:lines.append('No usable named shop relationships in the stored record.')
        if len(shops)>500 or len(entries)>40:lines.append('Results bounded; additional shop records omitted.')
    lines.append('Shop relationships do not establish sale direction, price, stock, access or current availability. Check in-game purchase terms.')
    return '\n'.join(lines)
