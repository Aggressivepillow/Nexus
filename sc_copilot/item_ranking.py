"""Conservative numeric snapshot comparison. Unit labels are declarations, not verified physics."""
import json
import re
from collections import Counter
from .gameplay import at,numeric,category_query

MAX_ROWS=20000
MAX_BYTES=64*1024*1024

def field_parts(field):
    if not isinstance(field,str) or len(field)>404 or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}(?:\.[A-Za-z_][A-Za-z0-9_]{0,79}){0,4}',field):
        raise ValueError('Use a numeric dot-separated field.')
    return field.split('.')

def unit(row,field):
    """Optional explicit archive metadata only; do not infer from field names."""
    parts=field_parts(field)
    parent=at(row,*parts[:-1])
    labels=[]
    if isinstance(parent,dict) and parts[-1]+'_unit' in parent:labels.append(parent[parts[-1]+'_unit'])
    meta=row.get('field_units')
    if isinstance(meta,dict) and field in meta:labels.append(meta[field])
    if not labels:return None
    if any(not isinstance(v,str) or not 1<=len(v)<=40 or v!=v.strip() or any(ord(c)<32 or ord(c)==127 for c in v) for v in labels):
        raise ValueError('Invalid declared field unit.')
    if len(set(labels))!=1:raise ValueError('Conflicting declared field units.')
    return labels[0]

def known_version(row):
    return row.get('version') or row.get('game_version')

def ranking(kb,category,field,direction,size,patch):
    parts=field_parts(field)
    if direction not in ('asc','desc'):raise ValueError('Use asc or desc.')
    if not isinstance(patch,str) or not patch.strip() or patch.casefold() in ('any','unknown','unversioned'):raise ValueError('Specify the exact known snapshot version.')
    candidates=[];total=0;scoped=0;invalid=0;missing=0;size_excluded=0;bytes_read=0
    with kb.connect() as db:
        db.execute('BEGIN')
        cursor=db.execute('SELECT name,body,source,length(CAST(body AS BLOB)) FROM records WHERE records MATCH ? AND category=? AND version=? LIMIT ?',(category_query(category),category,patch,MAX_ROWS+1))
        for name,body,source,nbytes in cursor:
            total+=1;bytes_read+=nbytes
            if total>MAX_ROWS or bytes_read>MAX_BYTES:raise ValueError('Ranking input exceeds bounded scan; narrow the dataset.')
            row=json.loads(body)
            if not isinstance(row,dict) or known_version(row)!=patch or row.get('name')!=name or not isinstance(name,str) or not name.strip():
                invalid+=1;continue
            uuid=row.get('uuid')
            if uuid is not None and (not isinstance(uuid,str) or not uuid.strip() or len(uuid)>200):
                invalid+=1;continue
            identity=('uuid',uuid.casefold()) if uuid else ('name',name.casefold())
            candidates.append((identity,name,source,row))
    identities=Counter(c[0] for c in candidates)
    names=Counter(c[1].casefold() for c in candidates)
    result=[];ambiguous=0;bad_unit=0
    for identity,name,source,row in candidates:
        if identities[identity]!=1 or (identity[0]=='name' and names[name.casefold()]!=1):
            ambiguous+=1;continue
        if size is not None and (not numeric(row.get('size')) or row['size']!=size):
            size_excluded+=1;continue
        scoped+=1
        value=at(row,*parts)
        if not numeric(value):missing+=1;continue
        try:declared=unit(row,field)
        except ValueError:bad_unit+=1;continue
        result.append((value,name,source,identity,declared))
    lines=[f'{category}: {field} {direction}, patch {patch}; {total} exact-version index rows.',
           f'{scoped} eligible unique records; {missing} missing/non-numeric; {ambiguous} ambiguous identity rows; {invalid} inconsistent metadata; {size_excluded} outside size filter; {bad_unit} invalid/conflicting unit declarations.']
    units={r[4] for r in result}
    if len(units)>1:
        lines.append('Ranking withheld: mixed declared units or missing unit metadata. No conversion or cross-unit comparison attempted.')
        return '\n'.join(lines)
    declared=next(iter(units),None)
    lines.append(f'{len(result)} comparable records. '+(f'Declared unit: {declared}; source semantics unverified.' if declared else 'Raw snapshot field values only; units and meaning unverified.'))
    result.sort(key=lambda x:((-x[0] if direction=='desc' else x[0]),x[1].casefold(),x[3]))
    for value,name,source,identity,_ in result[:20]:
        suffix=f'; {identity[0]} {identity[1]}' if identity[0]=='uuid' else '; name-only identity'
        lines.append(f'{name}: {value:g} [snapshot {patch}; {str(source)[:240]}{suffix}]')
    if not result:lines.append('No eligible numeric records.')
    return '\n'.join(lines)
