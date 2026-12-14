"""Snapshot equipment comparison and explicit player-maintained operational records."""
import json
import math
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from .gameplay import at, named, numeric, provenance, records
from .player_tools import label, amount, player_records, render

HELP = ('/item-categories; /item-fields category; /item-find category | field | asc/desc | size or any | patch; '
        '/item-compare category | name | name | field; /pledge-set name | currency | paid | status; /pledges; '
        '/ccu-estimate current value | target value | credit; /org-set org | role; /orgs; '
        '/threat-report location | low/medium/high | minutes valid | note; /threats location; /threat-clear location; '
        '/condition-set ship | component | percent | threshold; /maintenance ship; '
        '/telemetry-check; /crew-ready role | ready/busy/offline; /crew-board; /trip-estimate origin | destination | mission reward | trade net | costs | work minutes; /callout event')


def categories(kb):
    with kb.connect() as db:
        return [c for (c,) in db.execute("SELECT DISTINCT category FROM records WHERE category LIKE 'items\\_%' ESCAPE '\\' ORDER BY category")]


def category_for(kb, category):
    matches=[c for c in categories(kb) if c.casefold() in (category.casefold(),('items_'+category).casefold())]
    if len(matches)!=1: raise ValueError('Choose an exact item category using /item-categories.')
    return matches[0]


def fields(row, prefix='', depth=0):
    if depth>=5:return
    for k,v in row.items():
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,79}',k):continue
        path=prefix+k
        if numeric(v):yield path,v
        elif isinstance(v,dict):yield from fields(v,path+'.',depth+1)


def item_find(kb, category, field, direction, size, patch):
    cat=category_for(kb,category)
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*){0,4}',field) or direction not in ('asc','desc'):
        raise ValueError('Use a numeric dot-separated field and asc or desc.')
    s=None if size=='any' else amount(size)
    if not patch.strip() or patch=='any':raise ValueError('Specify the exact snapshot version to avoid mixing patches.')
    result=[]
    for r in records(kb,cat):
        value=at(r,*field.split('.'))
        if r.get('version')==patch and (s is None or r.get('size')==s) and numeric(value):result.append((value,r))
    result.sort(key=lambda x:((-x[0] if direction=='desc' else x[0]),str(x[1].get('name',''))))
    return '\n'.join([f'{cat}: {field} {direction}, patch {patch}; {len(result)} comparable records. Raw snapshot field values only; confirm units and meaning.']+[f"{r.get('name')}: {v:g}{provenance(r)}" for v,r in result[:20]])


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS crew_readiness (role TEXT PRIMARY KEY, player TEXT NOT NULL, state TEXT NOT NULL, observed REAL NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS pledges (name TEXT PRIMARY KEY COLLATE NOCASE, currency TEXT, paid TEXT, status TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS threat_reports (location TEXT PRIMARY KEY COLLATE NOCASE, level TEXT, note TEXT, observed REAL, expires REAL)')
    db.execute('CREATE TABLE IF NOT EXISTS conditions (ship TEXT COLLATE NOCASE, component TEXT COLLATE NOCASE, percent REAL, threshold REAL, observed REAL, PRIMARY KEY(ship,component))')


def money(value):
    try:d=Decimal(value)
    except InvalidOperation as e:raise ValueError('Invalid money value.') from e
    if not d.is_finite() or not 0<=d<=1000000000:raise ValueError('Money value out of range.')
    return d.quantize(Decimal('0.01'))


def now_stamp():return datetime.now(timezone.utc).timestamp()


def stamp(t):return datetime.fromtimestamp(t,timezone.utc).isoformat(timespec='seconds')


def callout(event,persona):
    lines={
        'disconnect':{'military':'Flight lead, verify communications.','engineer':'Connection marker recorded; confirm the client.','immersive':'Captain, check our link to the server.'},
        'build':{'military':'Flight lead, review the patch briefing.','technical':'Build marker changed; validate the dataset.','netrunner':'New build signal; verify local data.'},
        'ready':{'military':'Stations, report readiness.','veteran':'Take a moment to check your instruments.','casual':'Ready for the next step?'},
    }
    if event not in lines:raise ValueError('Choose disconnect, build or ready.')
    return lines[event].get(persona,{'disconnect':'Check your connection.','build':'Check the knowledge version.','ready':'Confirm readiness.'}[event])



CREW_READINESS_MAX_AGE=900
CREW_BRIEFING_LIMIT=5

def crew_briefing(kb,now=None):
    """Bounded, role-only spoken review of local readiness declarations."""
    now=now_stamp() if now is None else now
    if not numeric(now):raise ValueError('Invalid briefing time.')
    with kb.connect() as db:
        existing={n for n, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'plan_crew' not in existing:
            rows=[]
        elif 'crew_readiness' not in existing:
            rows=[(r,None,None) for r, in db.execute('SELECT role FROM plan_crew ORDER BY role LIMIT 101')]
        else:
            rows=db.execute('SELECT c.role,r.state,r.observed FROM plan_crew c LEFT JOIN crew_readiness r ON c.role=r.role AND c.player=r.player ORDER BY c.role LIMIT 101').fetchall()
    if not rows:return [('balanced','Crew briefing: no local role assignments recorded. Confirm crew availability in game.')]
    personas={'pilot':'veteran','gunner':'military','engineer':'engineer','medic':'balanced','miner':'technical','salvage':'technical'}
    priority={'offline':0,'busy':1,'unknown':2,'ready':3}
    entries=[]
    for role,state,observed in rows:
        fresh=(numeric(observed) and 0<=now-observed<=CREW_READINESS_MAX_AGE and state in ('ready','busy','offline'))
        status=state if fresh else 'unknown'
        role=role[:100]
        message=(f'{role}: manually reported {status}. Confirm current status.' if fresh else
                 f'{role}: current readiness unknown; missing, stale or invalid declaration. Request confirmation.')
        entries.append((priority[status],role,personas.get(role.casefold(),'balanced'),message))
    entries.sort(key=lambda e:(e[0],e[1].casefold(),e[1]))
    lines=[('balanced','Crew readiness briefing. Local manual declarations only; no live crew communications or telemetry.')]
    lines.extend((e[2],e[3]) for e in entries[:CREW_BRIEFING_LIMIT])
    if len(entries)>CREW_BRIEFING_LIMIT:
        lines.append(('balanced','Additional role assignments omitted. Review the full crew board.'))
    return lines


def command(kb,verb,args):
    if verb=='/telemetry-check' and not args:
        from .telemetry_check import probe
        return probe()
    if verb=='/item-categories' and not args:return 'Snapshot item categories:\n'+'\n'.join(categories(kb))
    if verb=='/item-fields' and len(args)==1:
        cat=category_for(kb,args[0]);rows=records(kb,cat);counts={}
        for row in rows:
            for field,_ in fields(row):counts[field]=counts.get(field,0)+1
        return 'Numeric fields (coverage counts, not unit definitions):\n'+'\n'.join(f'{k}: {v}/{len(rows)}' for k,v in sorted(counts.items()))[:18000]
    if verb=='/item-find' and len(args)==5:return item_find(kb,*args)
    if verb=='/item-compare' and len(args)==4:
        cat=category_for(kb,args[0]);a,b=(named(kb,cat,n) for n in args[1:3]);field=args[3]
        if not a.get('version') or a['version']!=b.get('version'):raise ValueError('Comparison requires matching known snapshot versions.')
        vals=[at(r,*field.split('.')) for r in (a,b)]
        if not all(numeric(v) for v in vals):raise ValueError('Field missing or not numeric.')
        return f'{field}: {a["name"]} {vals[0]:g}; {b["name"]} {vals[1]:g}. Difference (second minus first): {vals[1]-vals[0]:g}. Raw snapshot values, not fit proof.{provenance(a)}'
    if verb=='/ccu-estimate' and len(args)==3:
        current,target,credit=map(money,args)
        if target<=current:raise ValueError('Target value must exceed current value.')
        delta=target-current
        return f'Entered same-currency value difference: {delta:.2f}; remaining after entered credit: {max(Decimal(0),delta-credit):.2f}. Not a store quote; verify CCU eligibility, tax, warbond and credit rules with RSI.'
    if verb=='/org-set' and len(args)==2:return 'Local org record (not synced):\n'+render(player_records(kb,'org',*args))
    if verb=='/orgs' and not args:return 'Local org records:\n'+render(player_records(kb,'org'))
    if verb=='/callout' and len(args)==1:
        from .intelligence import preferences
        return callout(args[0],preferences(kb).get('persona','balanced'))
    if verb=='/trip-estimate' and len(args)==6:
        from .operations import tables as plan_tables,shortest_path
        a,b=(named(kb,'locations',n)['name'] for n in args[:2]);reward,costs,work=map(amount,(args[2],args[4],args[5]));trade=float(args[3])
        if not math.isfinite(trade) or abs(trade)>1e12:raise ValueError('Invalid trade net.')
        with kb.connect() as db:plan_tables(db);edges=db.execute('SELECT * FROM plan_legs').fetchall()
        result=shortest_path(edges,a,b)
        if result is None:return 'No connected directed route in your manual graph.'
        mins,path=result;total=mins+work
        if total<=0:raise ValueError('Total time must be positive.')
        net=reward+trade-costs
        return f'Manual combined itinerary: {" → ".join(path)}; {mins:g} travel + {work:g} work min; estimated net {net:,.2f} aUEC; {net/total*60:,.2f} aUEC/hour. No live route/mission availability or fuel validation.'
    if verb=='/crew-ready' and len(args)==2:
        from .operations import tables as plan_tables
        role,status=args
        if status not in ('ready','busy','offline'):raise ValueError('Choose ready, busy or offline.')
        with kb.connect() as db:
            plan_tables(db);tables(db)
            row=db.execute('SELECT player FROM plan_crew WHERE role=?',(role,)).fetchone()
            if not row:raise ValueError('Assign exact role with /crew-set first.')
            db.execute('INSERT OR REPLACE INTO crew_readiness VALUES (?,?,?,?)',(role,row[0],status,now_stamp()))
        return 'Saved manually declared local readiness.'
    if verb=='/crew-board' and not args:
        from .operations import tables as plan_tables
        with kb.connect() as db:
            plan_tables(db);tables(db);crew=db.execute('SELECT c.role,c.player,r.state,r.observed FROM plan_crew c LEFT JOIN crew_readiness r ON r.role=c.role AND r.player=c.player ORDER BY c.role').fetchall()
        return 'Local crew board, readiness manually entered (not synced):\n'+'\n'.join(f'{r}: {p} — {state or "unknown"}'+(f' at {stamp(t)}' if t is not None else '') for r,p,state,t in crew)
    if verb not in ('/pledge-set','/pledges','/threat-report','/threat-report-source','/threats','/threat-clear','/condition-set','/maintenance'):return None
    with kb.connect() as db:
        tables(db)
        if verb=='/pledge-set' and len(args)==4:
            name,currency,paid,status=args;currency=currency.upper()
            if not re.fullmatch('[A-Z]{3}',currency) or status not in ('owned','buyback','upgrade','gifted','melted'):raise ValueError('Use three-letter currency and owned/buyback/upgrade/gifted/melted.')
            name=label(name);paid=str(money(paid));db.execute('BEGIN IMMEDIATE')
            from .record_history import append
            old=db.execute('SELECT currency,paid,status FROM pledges WHERE name=?',(name,)).fetchone()
            append(db,'pledge',name,'set',{'before':old,'currency':currency,'paid':paid,'status':status})
            db.execute('INSERT OR REPLACE INTO pledges VALUES (?,?,?,?)',(name,currency,paid,status));return 'Saved manual pledge record; no RSI account access.'
        if verb=='/pledges' and not args:return 'Player-entered pledge ledger, not RSI verified:\n'+'\n'.join(f'{n}: {c} {p} ({s})' for n,c,p,s in db.execute('SELECT * FROM pledges ORDER BY name'))
        if (verb=='/threat-report' and len(args)==4) or (verb=='/threat-report-source' and len(args)==5):
            loc,level,minutes,*extra=args;loc=named(kb,'locations',loc)['name'];minutes=amount(minutes)
            source=label(extra[0]) if len(extra)==2 else 'player report (source unspecified)';note=label(extra[-1])
            if level not in ('low','medium','high') or not 0<minutes<=1440:raise ValueError('Choose low/medium/high and 0–1440 minutes.')
            db.execute('BEGIN IMMEDIATE');t=now_stamp()
            from .record_history import append
            append(db,'threat',loc,'set',{'level':level,'note':note,'declared_source':source,'observed':t,'expires':t+minutes*60})
            db.execute('INSERT OR REPLACE INTO threat_reports VALUES (?,?,?,?,?)',(loc,level,note,t,t+minutes*60));return 'Saved your local report, not live or community-verified threat data.'
        if verb=='/threat-clear' and len(args)==1:
            db.execute('BEGIN IMMEDIATE')
            from .record_history import append
            if db.execute('DELETE FROM threat_reports WHERE location=?',(args[0],)).rowcount:append(db,'threat',args[0],'clear',{})
            return 'Local report cleared.'
        if verb=='/threats' and len(args)==1:
            loc=named(kb,'locations',args[0])['name'];r=db.execute('SELECT level,note,observed,expires FROM threat_reports WHERE location=?',(loc,)).fetchone()
            if not r:return 'Threat unknown: no local report. Absence of a report does not mean safe.'
            level,note,t,end=r
            if end<=now_stamp():return f'Threat unknown: local report expired at {stamp(end)}; historical note: {note}'
            return f'Player-reported {level} concern at {loc}: {note}; observed {stamp(t)}; expires {stamp(end)}. Not live verification.'
        if verb=='/condition-set' and len(args)==4:
            ship,component=args[:2];percent,threshold=map(amount,args[2:]);ship=named(kb,'ships',ship)['name']
            if percent>100 or threshold>100:raise ValueError('Condition and reminder threshold must be 0–100.')
            component=label(component);db.execute('BEGIN IMMEDIATE')
            from .record_history import append
            old=db.execute('SELECT percent,threshold FROM conditions WHERE ship=? AND component=?',(ship,component)).fetchone()
            append(db,'condition',ship,'set',{'component':component,'before':old,'percent':percent,'threshold':threshold})
            db.execute('INSERT OR REPLACE INTO conditions VALUES (?,?,?,?,?)',(ship,component,percent,threshold,now_stamp()));return 'Saved manual condition reading; not live telemetry.'
        if verb=='/maintenance' and len(args)==1:
            ship=named(kb,'ships',args[0])['name'];rows=db.execute('SELECT component,percent,threshold,observed FROM conditions WHERE ship=? ORDER BY component',(ship,)).fetchall()
            return 'Manual component condition register (verify in-game):\n'+'\n'.join(f'{c}: {p:g}% at {stamp(t)}; '+('REVIEW/REPAIR REMINDER' if p<=h else 'above entered threshold') for c,p,h,t in rows)
    raise ValueError('Invalid argument count; use /help.')


def export_crew_board(kb,path):
    """User-selected shareable snapshot. No remote services or account access."""
    from pathlib import Path
    from .operations import tables as plan_tables
    with kb.connect() as db:
        plan_tables(db);tables(db)
        rows=db.execute('SELECT c.role,c.player,r.state,r.observed FROM plan_crew c LEFT JOIN crew_readiness r ON r.role=c.role AND r.player=c.player ORDER BY c.role').fetchall()
    if len(rows)>100:raise ValueError('Crew board exceeds 100 assignments.')
    packet={'format':'sc-copilot-crew-v1','created':stamp(now_stamp()),'crew':[dict(zip(('role','player','state','observed'),row)) for row in rows]}
    with Path(path).open('x',encoding='utf-8') as f:json.dump(packet,f,ensure_ascii=False,indent=2)
    return f'Exported {len(rows)} manually declared assignments. Includes player names and readiness; share only with intended crew.'


def review_crew_board(path):
    from pathlib import Path
    p=Path(path)
    if p.stat().st_size>256*1024:raise ValueError('Crew file too large.')
    packet=json.loads(p.read_text(encoding='utf-8-sig'))
    if not isinstance(packet,dict) or packet.get('format')!='sc-copilot-crew-v1' or not isinstance(packet.get('crew'),list) or len(packet['crew'])>100:raise ValueError('Invalid crew share format.')
    lines=['External crew report (untrusted, not synced or verified; no local changes):']
    seen=set()
    for row in packet['crew']:
        if not isinstance(row,dict) or not isinstance(row.get('role'),str) or not isinstance(row.get('player'),str):raise ValueError('Invalid crew assignment.')
        role,player=label(row['role']),label(row['player']);state=row.get('state');observed=row.get('observed')
        if role.casefold() in seen or state not in (None,'ready','busy','offline') or (observed is not None and (not numeric(observed) or not 0<=observed<=253402300799)):raise ValueError('Invalid or duplicate crew status.')
        if (state is None)!=(observed is None):raise ValueError('Readiness timestamp mismatch.')
        seen.add(role.casefold());lines.append(f'{role}: {player} — {state or "unknown"}'+(f' at {stamp(observed)}' if observed is not None else ''))
    return '\n'.join(lines)
