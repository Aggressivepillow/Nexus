"""Read-only field comparison of uniquely identified, exact-version local records."""
import json
import math
from .reconciliation import validate_scope
from .wiki_refresh import matches_version
from .exploration import label

OMIT={'version','game_version','requested_version','retrieved_at','updated_at','created_at','api_url','web_url','provider','source'}
MISSING=object()
MAX_BYTES=8*1024*1024
MAX_FIELDS=5000

def read_one(db,category,version,selector,*,identity=False):
    column="lower(json_extract(body,'$.uuid'))" if identity else 'lower(name)'
    from .exact_index import exact_filter
    extra,params=exact_filter(category,None if identity else selector)
    rows=db.execute(f'SELECT name,body,source,length(CAST(body AS BLOB)) FROM records WHERE category=? AND version=? AND {column}=lower(?)'+extra+' LIMIT 2',(category,version,selector,*params)).fetchall()
    if len(rows)!=1:raise ValueError('Entity absent or ambiguous in selected exact snapshot; no fallback.')
    title,raw,source,size=rows[0]
    if size>MAX_BYTES:raise ValueError('Record exceeds comparison byte limit.')
    row=json.loads(raw)
    if not isinstance(row,dict) or not matches_version(row,version) or (row.get('name') or row.get('title'))!=title:
        raise ValueError('Inconsistent exact-version record metadata.')
    uid=row.get('uuid')
    if not isinstance(uid,str) or not uid or uid!=uid.strip() or len(uid)>200 or any(ord(c)<32 for c in uid):
        raise ValueError('Valid stable UUID required.')
    return title,row,source

def comparable(row):
    # Metadata keys are excluded at the root only. Preserve nested data and
    # distinguish absence, explicit null, booleans, numbers and strings.
    result={}
    def visit(value,path,depth):
        if depth>16 or len(result)>=MAX_FIELDS:raise ValueError('Field comparison complexity limit exceeded.')
        if isinstance(value,dict) and value:
            for k,v in sorted(value.items()):visit(v,path+(k,),depth+1)
        else:result[path]=value
    for k,v in sorted(row.items()):
        if k not in OMIT and k!='uuid':visit(v,(k,),1)
    return result

def render(value):
    if value is MISSING:return '[not recorded]'
    if isinstance(value,list):return f'[list: {len(value)} entries]'
    if isinstance(value,dict):return '[object]'
    return json.dumps(value,ensure_ascii=False,allow_nan=False)[:160]

def compare(kb,category,reference,target,entity):
    validate_scope(category,reference);validate_scope(category,target)
    if reference==target:raise ValueError('Select distinct exact versions.')
    entity=label(entity,200)
    with kb.connect() as db:
        db.execute('BEGIN')
        a,old,src1=read_one(db,category,reference,entity)
        uid=old['uuid']
        # Verify the reference identity is unique even if the name is unique.
        read_one(db,category,reference,uid,identity=True)
        b,new,src2=read_one(db,category,target,uid,identity=True)
    if new['uuid']!=uid:raise ValueError('UUID case mismatch; no cross-version join.')
    left,right=comparable(old),comparable(new)
    changes=[]
    counts={'changed':0,'reference only':0,'target only':0}
    for path in sorted(left.keys()|right.keys()):
        x,y=left.get(path,MISSING),right.get(path,MISSING)
        if x is not MISSING and y is not MISSING and json.dumps(x,sort_keys=True,allow_nan=False)==json.dumps(y,sort_keys=True,allow_nan=False):continue
        kind='reference only' if y is MISSING else 'target only' if x is MISSING else 'changed'
        counts[kind]+=1
        changes.append((path,kind,x,y))
    lines=[f'Exact-identity field comparison: {a} [{reference}] → {b} [{target}] | UUID {uid}',
           f'Reference source: {src1[:180]}; target source: {src2[:180]}.',
           f"{counts['changed']} changed fields; {counts['reference only']} reference-only fields; {counts['target only']} target-only fields."]
    for path,kind,x,y in changes[:50]:
        field=' / '.join(path)[:180]
        lines.append(f'{field} ({kind}): {render(x)} → {render(y)}'+(' (list content/order differs)' if isinstance(x,list) and isinstance(y,list) else ''))
    if len(changes)>50:lines.append(f'{len(changes)-50} additional field differences omitted.')
    if not changes:lines.append('No differences in compared fields.')
    lines.append('Raw local snapshot differences only. Missing fields are not zero, and array changes are not interpreted as additions/removals. No balance, unit, causation, official patch-note or LIVE release claim.')
    return '\n'.join(lines)
