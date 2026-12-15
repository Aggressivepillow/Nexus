"""Compare two explicitly selected local snapshots without inferring deletion or release status."""
import json
from collections import defaultdict
from .reconciliation import validate_scope
from .wiki_refresh import matches_version

MAX_ROWS=50000
MAX_BYTES=64*1024*1024
MAX_EXAMPLES=20

def compare(kb,category,reference,target):
    validate_scope(category,reference);validate_scope(category,target)
    if reference==target:raise ValueError('Choose two distinct exact snapshot versions.')
    groups={reference:defaultdict(list),target:defaultdict(list)}
    counts={v:{'rows':0,'missing_identity':0,'inconsistent':0} for v in groups}
    transferred=0
    with kb.connect() as db:
        db.execute('BEGIN')
        cursor=db.execute('SELECT name,body,version,length(CAST(body AS BLOB)) FROM records WHERE category=? AND version IN (?,?) ORDER BY rowid LIMIT ?',(category,reference,target,MAX_ROWS+1))
        for name,body,version,size in cursor:
            counts[version]['rows']+=1
            transferred+=size
            if sum(c['rows'] for c in counts.values())>MAX_ROWS or transferred>MAX_BYTES:raise ValueError('Cross-patch scan limit exceeded; narrow the local dataset.')
            row=json.loads(body)
            if not isinstance(row,dict) or not matches_version(row,version) or (row.get('name') or row.get('title') or row.get('uuid'))!=name:
                counts[version]['inconsistent']+=1;continue
            uid=row.get('uuid')
            if not isinstance(uid,str) or not uid.strip() or uid!=uid.strip() or len(uid)>200 or any(ord(c)<32 or ord(c)==127 for c in uid):
                counts[version]['missing_identity']+=1;continue
            groups[version][uid.casefold()].append((uid,name))
    ambiguous={key for g in groups.values() for key,rows in g.items() if len(rows)!=1}
    left,right=groups[reference],groups[target]
    case_conflicts={key for key in left.keys() & right.keys() if key not in ambiguous and left[key][0][0]!=right[key][0][0]}
    excluded=ambiguous|case_conflicts
    l=set(left)-excluded;r=set(right)-excluded
    shared=l&r;missing=l-r;new=r-l
    renamed={k for k in shared if left[k][0][1]!=right[k][0][1]}
    # Name collisions with different identities are review leads, not automatic joins.
    left_names=defaultdict(set);right_names=defaultdict(set)
    for k in missing:left_names[left[k][0][1].casefold()].add(k)
    for k in new:right_names[right[k][0][1].casefold()].add(k)
    name_overlap=sorted(left_names.keys() & right_names.keys())
    lines=[f'Local entity comparison: {category}, reference {reference}, target {target}.']
    for v in (reference,target):
        c=counts[v]
        lines.append(f"{v}: {c['rows']} indexed rows; {c['missing_identity']} missing/invalid UUID; {c['inconsistent']} inconsistent metadata; {len(groups[v])} UUID groups.")
    lines.extend([f'{len(shared)} shared exact UUID identities; {len(renamed)} changed names.',
                  f'{len(missing)} reference-only identities (target acquisition review leads); {len(new)} target-only identities.',
                  f'{len(ambiguous)} repeated UUID groups; {len(case_conflicts)} case-variant UUID conflicts across versions; excluded from identity comparison.',
                  f'{len(name_overlap)} same-name groups among unmatched identities; do not merge by name.'])
    for title,keys,g in [('Reference-only',missing,left),('Target-only',new,right),('Renamed',renamed,right)]:
        lines.append(title+' examples:')
        for k in sorted(keys,key=lambda k:(g[k][0][1].casefold(),k))[:MAX_EXAMPLES]:
            uid,name=g[k][0]
            desc=f'{left[k][0][1]} → {name}' if title=='Renamed' else name
            lines.append(f'  {desc[:200]} | {uid}')
        if len(keys)>MAX_EXAMPLES:lines.append(f'  {len(keys)-MAX_EXAMPLES} additional identities omitted.')
    for n in name_overlap[:MAX_EXAMPLES]:lines.append(f'  Unmatched name overlap: {n[:200]}')
    if not counts[reference]['rows'] or not counts[target]['rows']:lines.append('One or both snapshots lack local rows; no completeness ratio inferred.')
    lines.append('Reference-only means absent from the selected local target, not retired or unavailable upstream. Target-only does not establish newly released content. Historical rows remain unchanged; review authorized source before acquisition. No network request.')
    return '\n'.join(lines)
