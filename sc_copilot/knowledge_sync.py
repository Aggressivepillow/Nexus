"""Opt-in rolling refresh using public, bounded, versioned provider acquisition."""
import hashlib
import json
import re
import tempfile
from collections import defaultdict
from pathlib import Path
from .wiki_refresh import ITEM_GROUPS, fetch_category, discover_default_version
from .automatic_refresh import run, integrity_gate
from .delta import apply_delta, LIMIT
from .index_refresh import export_index, merge_index, INDEXES
from .provider_details import DETAILS, detail_coverage, export_details
from .market_schedule import discover_catalog, rotate, refresh

TARGETS=('ships','locations','missions','lifeforms')+tuple('group:'+g for g in ITEM_GROUPS)+(
    'commodities_index','galactapedia_index','comm_links_index',
    'commodities_details','galactapedia_details','comm_links_details','market','blueprints_index')
ARCHIVES={'lifeforms','galactapedia_index','comm_links_index','galactapedia_details','comm_links_details'}

# Independent target deadlines; one admitted job at a time, with round-robin
# fairness among due targets. These are attempt intervals, not freshness guarantees.
def cadence(target):
    if target not in TARGETS:raise ValueError('Unknown sync target.')
    if target=='market':return 1800
    if target in DETAILS:return 900
    if target=='comm_links_index':return 3600
    if target in ('lifeforms','galactapedia_index'):return 86400
    if target=='commodities_index':return 21600
    return 21600

def next_target(deadlines,now,cursor=0):
    if type(cursor) is not int or cursor<0:raise ValueError('Invalid sync cursor.')
    for i in range(len(TARGETS)):
        pos=(cursor+i)%len(TARGETS)
        target=TARGETS[pos]
        if deadlines.get(target,0)<=now:return pos,target
    return None

def outcome_kind(target,report):
    if report.startswith('Scheduled refresh deferred'):return 'deferred'
    if report.startswith('Operation failed:'):return 'failed'
    if target=='market':
        match=re.search(r'(\d+)/(\d+) commodities refreshed\.',report)
        if not match or int(match[1])==0:return 'failed'
        return 'completed batch' if match[1]==match[2] else 'partial batch'
    if 'No indexed details available' in report:return 'no index'
    return 'completed batch' if target in DETAILS else 'completed acquisition'

def versioned_targets():
    return tuple(t for t in TARGETS if t not in ARCHIVES and t!='market')

def freshness_label(target,now,success,scope,provider_version):
    if not 0<success<=now:return 'no successful acquisition recorded'
    if target in versioned_targets() and provider_version and scope!=provider_version:
        return 'older or unknown requested scope'
    if now-success>2*cadence(target):return 'overdue acquisition evidence'
    return 'recent successful batch' if target in DETAILS or target=='market' else 'recent successful acquisition'

def outcome_delay(target,report):
    if report.startswith('Scheduled refresh deferred'):return 900
    if report.startswith('Operation failed:'):return 1800
    if target=='market' and 'provider rate limited' in report:return 900
    if target=='market' and 'refresh failed (' in report:return 1800
    if outcome_kind(target,report) in ('failed','no index'):return 1800
    return cadence(target)

def apply_internal(kb, category, path, gate):
    if not path.exists():return 'No changes.'
    with path.open('rb') as stream:raw=stream.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError('Internal proposal exceeds limit.')
    def preflight(db,prepared):
        if set(prepared)!={category}:raise ValueError('Unexpected internal proposal category.')
        rows=prepared[category][1]
        if not rows:raise ValueError('Empty internal category.')
        old=[json.loads(body) for body, in db.execute('SELECT body FROM records WHERE category=?',(category,))]
        gate(old,rows)
    return f'{apply_delta(kb,path,hashlib.sha256(raw).hexdigest(),preflight=preflight,precommit=integrity_gate)} rows committed.'

def index_update(kb,target,version):
    def gate(old,rows):
        merged,_=merge_index(target,old,rows,version)
        if merged!=rows:raise ValueError('Index proposal would discard records or fields.')
    with tempfile.TemporaryDirectory(prefix='.ks-index-',dir=kb.path.parent) as folder:
        path=Path(folder)/'index.json'
        export_index(kb,target,version,path)
        return apply_internal(kb,target,path,gate)

def detail_update(kb,target,version,*,offset=0,probe=False):
    coverage=detail_coverage(kb,target,version,offset=offset)
    ids=coverage['next_ids'][:1 if probe else 8]
    _,key,_,versioned=DETAILS[target]
    def identity(row):return (str(row[key]),row.get('requested_version','') if versioned else '')
    if not ids:
        # Revisit the oldest previously retrieved indexed details once missing IDs are filled.
        index=target.removesuffix('_details')+'_index'
        with kb.connect() as db:
            indexed={identity(json.loads(body)) for body, in db.execute('SELECT body FROM records WHERE category=?',(index,))}
            candidates=[]
            for body, in db.execute('SELECT body FROM records WHERE category=?',(target,)):
                row=json.loads(body); ident=identity(row)
                if ident in indexed and ident[1]==(version if versioned else ''):
                    candidates.append((row.get('retrieved_at',0),ident[0]))
        ordered=[ident for _,ident in sorted(candidates)]
        if ordered:
            start=offset%len(ordered);ordered=ordered[start:]+ordered[:start]
        ids=ordered[:1 if probe else 8]
    if not ids:return 'No indexed details available; index coverage incomplete.'
    selected={(i,version if versioned else '') for i in ids}
    def gate(old,rows):
        before={identity(r):r for r in old};after={identity(r):r for r in rows}
        if len(before)!=len(old) or len(after)!=len(rows) or not set(before)<=set(after):
            raise ValueError('Detail proposal discards or duplicates records.')
        if any(before.get(k)!=v and k not in selected for k,v in after.items()):
            raise ValueError('Detail proposal changes unselected records.')
    with tempfile.TemporaryDirectory(prefix='.ks-detail-',dir=kb.path.parent) as folder:
        path=Path(folder)/'detail.json'
        export_details(kb,target,ids,version,path)
        return apply_internal(kb,target,path,gate)

def group_update(kb,group,version,*,fetcher=fetch_category,updater=run):
    rows=fetcher('items_group',version,item_group=group)
    groups=defaultdict(list)
    for row in rows:
        kind=row.get('type')
        if not isinstance(kind,str) or not re.fullmatch(r'[A-Za-z0-9_]{1,80}',kind):
            raise ValueError('Unsupported item type; group not applied.')
        groups['items_'+kind].append(row)
    if not groups:raise ValueError('Empty item group.')
    if len(groups)>200:raise ValueError('Item type count exceeds limit.')
    from .reconciliation import export
    reports=[]
    for category,items in sorted(groups.items()):
        def exporter(kb,selection,patch,path,items=items):
            return export(kb,[selection],patch,path,fetcher=lambda c,v:items)
        reports.append(category+': '+updater(kb,category,version,exporter=exporter))
    return '\n'.join(reports)

def detail_recovery(offset,probe,failed):
    """Switch to individual records after a failed batch, then rotate on individual failure."""
    if not failed:return 0,False
    if not probe:return offset,True
    return offset+1,True

def step(kb,target,market_cursor=0,*,detail_offset=0,detail_probe=False,version_observed=None):
    from .wiki_cache import during_sync
    with during_sync(kb) as stats:
        report,cursor=_step(kb,target,market_cursor,detail_offset=detail_offset,detail_probe=detail_probe,version_observed=version_observed)
    if stats['downloaded'] or stats['reused']:
        report+=f"\nWiki pages downloaded: {stats['downloaded']}. Reused from disk: {stats['reused']} ({stats['bytes']:,} bytes)."
    return report,cursor

def _step(kb,target,market_cursor=0,*,detail_offset=0,detail_probe=False,version_observed=None):
    if target not in TARGETS:raise ValueError('Unknown sync target.')
    if target=='market':
        names=discover_catalog(kb)
        selected,next_cursor=rotate(names,market_cursor%len(names))
        return refresh(kb,selected),next_cursor
    version='' if target in ARCHIVES else discover_default_version()
    if version and version_observed is not None:version_observed(version)
    if target.startswith('group:'):report=group_update(kb,target[6:],version)
    elif target in INDEXES:report=index_update(kb,target,version)
    elif target in DETAILS:report=detail_update(kb,target,version,offset=detail_offset,probe=detail_probe)
    else:report=run(kb,target,version)
    return f'{target} [{version or "archive"}]: {report}',market_cursor

def status(kb):
    with kb.connect() as db:
        counts=dict(db.execute('SELECT category,count(*) FROM records GROUP BY category'))
    lines=[f'Local database: {kb.path.resolve()}',f'Stored knowledge: {sum(counts.values()):,} records across {len(counts)} categories.',
           'Local knowledge coverage; counts are not proof of currentness or completeness.']
    for category in ('ships','locations','missions','creatures','npcs',*INDEXES,*DETAILS):
        lines.append(f'{category}: {counts.get(category,0)} rows')
    lines.append(f'Item types populated: {sum(c.startswith("items_") and n>0 for c,n in counts.items())}')
    lines.extend(f'{c}: {n}' for c,n in sorted(counts.items()) if c.startswith('items_'))
    for detail in ('galactapedia_details','comm_links_details'):
        try:
            c=detail_coverage(kb,detail)
            lines.append(f'{detail}: {c["covered"]}/{c["indexed"]} indexed IDs have details; {c["missing"]} missing.')
        except ValueError:lines.append(detail+': coverage validation failed; audit local records.')
    lines.append('Market quotes are community reports. Lore indexes and detail batches do not establish full patch-note or gameplay-guide coverage.')
    return '\n'.join(lines)
