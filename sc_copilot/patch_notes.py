"""Find patch-note references in locally acquired Comm-Link metadata.
Titles are hints, not proof of an official release or a complete changelog.
"""
import json
import re
from datetime import datetime,timezone
PATTERN=re.compile(r'\b(?:patch\s*notes?|release\s*notes?|alpha\s+\d+\.\d+(?:\.\d+)?)\b',re.I)
def report(kb):
    with kb.connect() as db:
        details=set()
        for body, in db.execute("SELECT body FROM records WHERE category='comm_links_details' LIMIT 50001"):
            row=json.loads(body)
            if isinstance(row,dict) and row.get('id') is not None:details.add(str(row['id']))
        matches=[]
        for body, in db.execute("SELECT body FROM records WHERE category='comm_links_index' LIMIT 50001"):
            row=json.loads(body)
            title=row.get('title','')
            if isinstance(title,str) and PATTERN.search(title):
                ident=str(row.get('id',''))
                date=row.get('created_at','')
                if not isinstance(date,str):date=''
                matches.append((date,ident,title))
    lines=[f'{len(matches)} local patch/release-note title matches (not a complete official patch history).']
    for date,ident,title in sorted(matches,reverse=True)[:100]:
        lines.append(f'{date[:30]} | {title[:200]} | ID {ident[:128]} | '+('detail acquired' if ident in details else 'metadata only'))
    lines.append('Use exact game build and original source to verify changes. No network request; current release status not inferred.')
    return '\n'.join(lines)
