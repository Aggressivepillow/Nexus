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

OFFICIAL_INDEX='https://robertsspaceindustries.com/en/patch-notes'
VERSION=re.compile(r'(?<![\d.])\d+\.\d+(?:\.\d+)?(?![\d.])')
def reference_url(row):
    from urllib.parse import urlsplit
    for key in ('rsi_url','web_url','link'):
        url=row.get(key)
        if not isinstance(url,str) or len(url)>500 or any(ord(c)<33 for c in url):continue
        try:
            parts=urlsplit(url)
            if parts.scheme=='https' and parts.netloc in ('robertsspaceindustries.com','www.robertsspaceindustries.com') and parts.path.startswith(('/comm-link/','/en/comm-link/','/patch-notes/','/en/patch-notes/','/spectrum/')):
                return url
        except ValueError:continue
    return None

def find(kb,version='',channel=''):
    if version and not VERSION.fullmatch(version):raise ValueError('Use a semantic patch such as 4.10.3.')
    channel=channel.upper()
    if channel not in ('','LIVE','PTU','EPTU'):raise ValueError('Choose LIVE, PTU or EPTU.')
    matches=[]
    with kb.connect() as db:
        acquired=set()
        for body, in db.execute("SELECT body FROM records WHERE category='comm_links_details' LIMIT 50001"):
            row=json.loads(body)
            if isinstance(row,dict) and row.get('id') is not None:acquired.add(str(row['id']))
        for body, in db.execute("SELECT body FROM records WHERE category='comm_links_index' LIMIT 50001"):
            row=json.loads(body)
            if not isinstance(row,dict):continue
            title=row.get('title')
            if not isinstance(title,str) or not PATTERN.search(title):continue
            if version and version not in VERSION.findall(title):continue
            labels=set(re.findall(r'\b(?:EPTU|PTU|LIVE)\b',title.upper()))
            if channel and channel not in labels:continue
            date=row.get('created_at','')
            date=date if isinstance(date,str) else ''
            ident=str(row.get('id',''))
            matches.append((date,ident,title,', '.join(sorted(labels)) or 'unspecified',reference_url(row),ident in acquired))
    matches.sort(key=lambda r:(r[0],r[1]),reverse=True)
    lines=[f'{len(matches)} locally indexed patch references; title-based evidence only, not verified release status.']
    for date,ident,title,label,url,detail in matches[:30]:
        lines.append(f'{date[:30]} | {title[:180]} | channel in title: {label} | ID {ident[:80]} | '+('detail acquired' if detail else 'metadata only'))
        if url:lines.append('Original source reference (not fetched): '+url)
    if len(matches)>30:lines.append('Additional matches omitted; narrow by patch or channel.')
    lines.append('Official patch-note index: '+OFFICIAL_INDEX)
    lines.append('PTU and EPTU testing titles are not proof of LIVE deployment. Absence is not proof that a change never occurred. Verify exact build and original note before relying on mechanics.')
    return '\n'.join(lines)
