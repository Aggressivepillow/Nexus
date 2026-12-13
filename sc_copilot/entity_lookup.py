"""Exact snapshot entity resolution; report ambiguity instead of choosing a variant."""
import json,re
from .operations import label


def lookup(kb,category,version,selector):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',category):raise ValueError('Exact category required.')
    version=label(version);selector=label(selector)
    if version.casefold()=='unknown':raise ValueError('Explicit recorded version required.')
    uid=selector[5:] if selector.startswith('uuid:') else None
    with kb.connect() as db:
        # Category and exact version constrain retrieval. UUIDs are exact JSON values, not name guesses.
        sql='SELECT name,body,source FROM records WHERE category=? AND version=?'
        params=[category,version]
        if uid is None:sql+=' AND lower(name)=lower(?)';params.append(selector)
        else:sql+=" AND json_extract(body,'$.uuid')=?";params.append(uid)
        rows=db.execute(sql+' ORDER BY rowid LIMIT 21',params).fetchall()
    if not rows:return 'No exact matching entity in this snapshot; no alternative version inferred.'
    lines=[f'{len(rows) if len(rows)<21 else "More than 20"} matching records in {category} [{version}].']
    if len(rows)!=1:lines.append('Ambiguous — choose a unique UUID and exact version; no entity selected.')
    for name,body,source in rows[:20]:
        obj=json.loads(body); lines.append(f'{name} | UUID: {obj.get("uuid","unknown")} | {source[:240]}')
        if len(rows)==1:lines.append(body[:4000]+(' … (truncated)' if len(body)>4000 else ''))
    return '\n'.join(lines)+'\nImported evidence only; identity or patch tags do not establish current game availability.'
