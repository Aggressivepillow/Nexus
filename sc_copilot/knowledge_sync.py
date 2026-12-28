"""Opt-in rolling refresh using public, bounded, versioned provider acquisition."""
import hashlib
import json
import time
import re
import tempfile
from collections import defaultdict
from pathlib import Path
from .wiki_refresh import ITEM_GROUPS, UNGROUPED_ITEMS, fetch_category, discover_default_version
from .automatic_refresh import run, integrity_gate
from .delta import apply_delta, LIMIT, APPLY_LOCK
from .index_refresh import export_index, merge_index, INDEXES
from .provider_details import DETAILS, detail_coverage, export_details
from .comm_link_sync import update as update_articles

TARGETS=('ships','locations','missions','lifeforms')+tuple('group:'+g for g in ITEM_GROUPS)+(
    'commodities_index','galactapedia_index','comm_links_index',
    'commodities_details','galactapedia_details','comm_links_details','market','blueprints_index')+UNGROUPED_ITEMS
ARCHIVES={'lifeforms','galactapedia_index','comm_links_index','galactapedia_details','comm_links_details'}

# Independent target deadlines; one admitted job at a time, with round-robin
# fairness among due targets. These are attempt intervals, not freshness guarantees.
DETAIL_STALE=30*86400   # saved lore articles are read again after a month
WEEK=7*86400   # owner request 2026-12-23: saved knowledge is looked at again at most this often; market prices stay live
def cadence(target):
    if target not in TARGETS:raise ValueError('Unknown sync target.')
    if target=='market':return 1800
    if target in DETAILS:return 900
    return WEEK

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
    if now-success>2*(cadence(target) if target=='market' else WEEK):return 'overdue acquisition evidence'
    return 'recent successful batch' if target in DETAILS or target=='market' else 'recent successful acquisition'

def outcome_delay(target,report):
    if report.startswith('Scheduled refresh deferred'):return 900
    if report.startswith('Operation failed:'):return 1800
    if target=='market' and 'provider rate limited' in report:return 900
    if target=='market' and 'refresh failed (' in report:return 1800
    if outcome_kind(target,report) in ('failed','no index'):return 1800
    if target in DETAILS:
        if 'More indexed details pending.' in report:return 300
        if 'All indexed details are already saved' in report:return WEEK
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

def stale_details(kb,target,identity,now=None):
    """IDs of saved, still indexed articles retrieved more than DETAIL_STALE ago, oldest first."""
    before=(time.time() if now is None else now)-DETAIL_STALE
    with kb.connect() as db:
        indexed={identity(json.loads(body)) for body, in db.execute('SELECT body FROM records WHERE category=?',(target.removesuffix('_details')+'_index',))}
        old=[]
        for body, in db.execute('SELECT body FROM records WHERE category=?',(target,)):
            row=json.loads(body); ident=identity(row)
            if ident in indexed and row.get('retrieved_at',0)<before:old.append((row.get('retrieved_at',0),ident[0]))
    return [ident for _,ident in sorted(old)]

def detail_update(kb,target,version,*,offset=0,probe=False):
    coverage=detail_coverage(kb,target,version,offset=offset)
    if target=='galactapedia_details' and not probe and coverage['missing']>8:
        # The listing endpoint carries full English text: fill large gaps in one pass.
        from .lore import update as bulk_lore
        return bulk_lore(kb)
    ids=coverage['next_ids'][:1 if probe else 8]
    _,key,_,versioned=DETAILS[target]
    def identity(row):return (str(row[key]),row.get('requested_version','') if versioned else '')
    if not ids and target in ARCHIVES:      # lore follows no game version and can be rewritten: again after a month
        old=stale_details(kb,target,identity);start=offset%len(old) if old else 0
        ids=(old[start:]+old[:start])[:1 if probe else 8]
    if not ids:      # saved details are not fetched again; a new game version brings a new index to fill
        return 'All indexed details are already saved; nothing to download.' if coverage.get('indexed') else 'No indexed details available; index coverage incomplete.'
    if target=='comm_links_details':
        report,after=update_articles(kb,ids)
        return detail_report(report,coverage,after)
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
        report=apply_internal(kb,target,path,gate)
    return detail_report(report,coverage,detail_coverage(kb,target,version))

def detail_report(report,coverage,after):
    if 'missing' in after:
        report+=f" Indexed details: {after['covered']}/{after['indexed']}, {after['missing']} missing."
        if after['missing'] and after['missing']<coverage['missing']:
            report+=' More indexed details pending.'
    return report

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
        # Item groups can share an item type and now download in parallel: hold the write lock from this type's
        # baseline read to its commit (no network inside) so two groups never race on one category.
        with APPLY_LOCK:reports.append(category+': '+updater(kb,category,version,exporter=exporter))
    return '\n'.join(reports)

def detail_recovery(offset,probe,failed):
    """Switch to individual records after a failed batch, then rotate on individual failure."""
    if not failed:return 0,False
    if not probe:return offset,True
    return offset+1,True

def step(kb,target,market_cursor=0,*,detail_offset=0,detail_probe=False,version_observed=None,saved_for=''):
    from .wiki_cache import during_sync
    with during_sync(kb) as stats:
        report,cursor=_step(kb,target,market_cursor,detail_offset=detail_offset,detail_probe=detail_probe,version_observed=version_observed,saved_for=saved_for)
    if stats['downloaded'] or stats['reused']:
        report+=f"\nWiki pages downloaded: {stats['downloaded']}. Reused from disk: {stats['reused']} ({stats['bytes']:,} bytes)."
    return report,cursor

def _step(kb,target,market_cursor=0,*,detail_offset=0,detail_probe=False,version_observed=None,saved_for=''):
    if target not in TARGETS:raise ValueError('Unknown sync target.')
    if target=='market':
        from .market_all import refresh as refresh_all
        from .refinery_yields import keep_fresh   # two small UEX lists, at most once a week
        report=refresh_all(kb);note=keep_fresh(kb)
        return (report+'\n'+note if note else report),market_cursor
    version='' if target in ARCHIVES else discover_default_version()
    if version and version_observed is not None:version_observed(version)
    if version and saved_for==version and target not in DETAILS:      # details fetch only what is missing
        return f'{target} [{version}]: already saved for this game version; not downloaded again.',market_cursor
    if target.startswith('group:'):report=group_update(kb,target[6:],version)
    elif target in INDEXES:report=index_update(kb,target,version)
    elif target in DETAILS:report=detail_update(kb,target,version,offset=detail_offset,probe=detail_probe)
    else:report=run(kb,target,version)
    return f'{target} [{version or "archive"}]: {report}',market_cursor

def audit_snapshot(kb):
    details=[]
    warnings=[]
    """Read one consistent local snapshot without contacting providers."""
    from .provider_details import check_version, MAX_INDEX_ROWS
    from .core import strict_small_json
    with kb.connect() as db:
        db.execute('BEGIN')
        counts=dict(db.execute('SELECT category,count(*) FROM records GROUP BY category'))
        expected=('ships','locations','missions','creatures','npcs',*INDEXES,*DETAILS)
        empty=[key for key in expected if not counts.get(key)]
        lines=[f'Local database: {kb.path.resolve()}',
               f'Stored knowledge: {sum(counts.values()):,} records across {len(counts)} categories.',
               'Coverage compares local indexes with downloaded details. Provider completeness and freshness remain unknown.',
               'Empty categories: '+(', '.join(empty) or 'none among tracked categories'),
               'Item types populated: '+str(sum(k.startswith('items_') for k in counts)),
               '', 'Indexed detail coverage']
        versions=set()
        try:
            size=0
            for n,(body,) in enumerate(db.execute("SELECT body FROM records WHERE category IN ('commodities_index','commodities_details')"),1):
                size+=len(body.encode('utf-8'))
                if n>2*MAX_INDEX_ROWS or size>2*LIMIT:raise ValueError()
                row=strict_small_json(body,max_depth=64)
                version=row['requested_version']
                check_version(version)
                versions.add(version)
                if len(versions)>64:raise ValueError()
        except (TypeError,KeyError,ValueError):
            warnings.append('Incomplete commodity version inventory')
            lines.append('Commodity version inventory incomplete or invalid. Review imported records.')
        if not versions:lines.append('commodities_details: no valid local version index available.')
        if not versions:details.append(dict(target="commodities_details",version="",error="No index"))
        for target in DETAILS:
            for version in (sorted(versions) if DETAILS[target][3] else ['']):
                label=target+' ['+(version or 'archive')+']'
                try:
                    c=detail_coverage(kb,target,version,db=db)
                except (TypeError,KeyError,ValueError):
                    details.append(dict(target=target,version=version,error='Invalid records'))
                    lines.append(label+': coverage validation failed. Review imported records.')
                    continue
                details.append(dict(target=target,version=version,**c))
                if not c['indexed']:
                    lines.append(f"{label}: index unavailable, {c['outside_index']} details outside index.")
                    continue
                lines.append(f"{label}: {c['covered']}/{c['indexed']} indexed IDs have details, {c['missing']} missing, {c['outside_index']} outside index.")
                if version:
                    lines.append(f"  Version confirmed: {c['confirmed']}. Requested version only: {c['requested_only']}.")
                if c['missing']:
                    lines.append('  Missing ID sample: '+', '.join(repr(i[:128]) for i in c['next_ids'][:8]))
        lines.extend(['','Automatic sync fills archive and current provider-version gaps first, up to eight IDs per batch. Historical commodity versions require manual acquisition.',
                      'Market quotes are community reports.','', 'Local record counts'])
        lines.extend(f'{key}: {counts.get(key,0)} rows' for key in (*expected,*sorted(set(counts)-set(expected))))
    def file_size(suffix):
        try:return kb.path.with_name(kb.path.name+suffix).stat().st_size
        except FileNotFoundError:return 0
        except OSError:return None
    return dict(report='\n'.join(lines),counts=counts,empty=empty,details=details,warnings=warnings,
                database=file_size(''),wal=file_size('-wal'),cache=file_size('.wiki-cache.sqlite'))


def status(kb):
    return audit_snapshot(kb)['report']
