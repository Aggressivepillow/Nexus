"""Manual game planning. All estimates are conditional, not live game state."""
from datetime import datetime, timezone
from . import eastern
from .gameplay import at, named, numeric, provenance
from .operations import label, number, check_fit, fit_assessment, KINDS
from .planning import ports

HELP = ('/build-create name | ship; /build-set name | port | type | component; /build-remove name | port; '
        '/build-show name; /builds; /build-delete name; /combat-model shield HP | hull HP | DPS | hit % | shield regen/s | hull reduction %; '
        '/profit activity | quantity | sale/unit | purchase/unit | costs | minutes | success %; '
        '/crew-guide role; /rumor location; /journal-add note; /journal; /journal-clear')


def combat_model(shield, hull, dps, hit, regen, reduction):
    s,h,d,a,r,b = (number(v,0,maxval) for v,maxval in zip((shield,hull,dps,hit,regen,reduction),(1e12,1e12,1e9,100,1e9,100)))
    effective=d*a/100
    shield_rate=effective-r
    hull_rate=effective*(1-b/100)
    if s and shield_rate<=0: return 'Scenario: shield does not deplete under these constant assumptions.'
    st=s/shield_rate if s else 0
    if h and hull_rate<=0: return f'Scenario: shield phase {st:.2f}s; hull does not deplete under these assumptions.'
    ht=h/hull_rate if h else 0
    return f'Manual game scenario: shield {st:.2f}s; hull {ht:.2f}s; total {st+ht:.2f}s. Assumes sequential pools, constant hit rate, regen and reduction; excludes faces, penetration, component damage, ammunition and maneuvering. Not a live prediction.'


def profit(activity, quantity, sale, purchase, costs, minutes, success):
    if activity.lower() not in ('mining','salvage','trade','hauling'): raise ValueError('Choose mining, salvage, trade or hauling.')
    q,s,p,c,m,prob=(number(v,lo,hi) for v,lo,hi in zip((quantity,sale,purchase,costs,minutes,success),(0,0,0,0,0.01,0),(1e7,1e9,1e9,1e12,1440,100)))
    gross=q*s; expense=q*p+c; net=gross-expense; expected=gross*prob/100-expense
    return f'{activity.title()} manual scenario: gross {gross:,.2f}; costs {expense:,.2f}; successful net {net:,.2f}; expected net {expected:,.2f} UEC; expected {expected*60/m:,.2f} UEC/h. Assumes costs paid even on failure, zero failed-run revenue, all quantity sold on success and full cycle duration included. Not live market data.'


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS custom_builds (name TEXT PRIMARY KEY COLLATE NOCASE, ship TEXT NOT NULL, version TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS custom_parts (build TEXT COLLATE NOCASE, port TEXT COLLATE NOCASE, kind TEXT NOT NULL, item TEXT NOT NULL, PRIMARY KEY(build,port))')
    db.execute('CREATE TABLE IF NOT EXISTS session_journal (id INTEGER PRIMARY KEY, stamp TEXT NOT NULL, kind TEXT NOT NULL, note TEXT NOT NULL)')


def fit_record(kb, ship, port, kind, item):
    if kind not in KINDS: raise ValueError('Unsupported component type.')
    row,p,component,reasons,unknown=fit_assessment(kb,ship,port,kind,item)
    if reasons or unknown: raise ValueError(check_fit(kb,ship,port,kind,item))
    # Only leaf edits are supported: replacing mounts can invalidate child hardpoints.
    if p.get('ports') or p.get('attached_vehicle') or (p.get('editable_children') and ('ports' not in p or p.get('ports') not in (None, []))) or component.get('ports'):
        raise ValueError('Mount/child hierarchy replacement not supported; use an editable leaf port.')
    return row,p,component


def generation_delta(kb, ship, edits):
    totals={'power':0.0,'cooling':0.0}; unknown=[]
    for port,kind,item in edits:
        try:
            _,p,new=fit_record(kb,ship['name'],port,kind,item)
            if kind not in ('PowerPlant','Cooler'): continue
            resource,path=('power',('power_plant','power_segment_generation')) if kind=='PowerPlant' else ('cooling',('cooler','coolant_segment_generation'))
            uid=p.get('equipped_item_uuid')
            if not uid: raise ValueError('Missing stock identity')
            from .gameplay import records
            old=[r for r in records(kb,'items_'+kind) if r.get('uuid')==uid and r.get('version')==ship.get('version')]
            if len(old)!=1: raise ValueError('Missing stock record')
            a,b=at(old[0],*path),at(new,*path)
            if not all(numeric(x) and x>=0 for x in (a,b)): raise ValueError('Missing generation')
            totals[resource]+=b-a
        except ValueError: unknown.append(port)
    lines=[]
    for resource,delta in totals.items():
        stock=at(ship,resource,'generation_segments')
        if unknown or not numeric(stock) or stock<0 or stock+delta<0: lines.append(f'{resource}: updated generation unknown')
        else: lines.append(f'{resource}: estimated generation {stock+delta:g} segments ({delta:+g} vs stock)')
    if unknown: lines.append('Unresolved substitutions: '+', '.join(unknown))
    return '\n'.join(lines)+'\nGeneration delta only; custom consumption, allocation, nested mounts and feasibility are not established.'


def build_command(kb, verb, args):
    with kb.connect() as db:
        tables(db)
        if verb=='/builds' and not args:
            return '\n'.join(f'{n}: {s} ({v})' for n,s,v in db.execute('SELECT * FROM custom_builds ORDER BY name')) or 'No saved builds.'
        if verb=='/build-create' and len(args)==2:
            name=label(args[0]); ship=named(kb,'ships',args[1])
            if not ship.get('version'): raise ValueError('Ship snapshot version required.')
            if db.execute('SELECT 1 FROM custom_builds WHERE name=?',(name,)).fetchone(): raise ValueError('Build already exists.')
            if db.execute('SELECT count(*) FROM custom_builds').fetchone()[0]>=100: raise ValueError('Build limit reached.')
            db.execute('INSERT INTO custom_builds VALUES (?,?,?)',(name,ship['name'],ship['version']));return 'Saved stock-based build draft.'
        if not args: raise ValueError('Build name required.')
        build=db.execute('SELECT * FROM custom_builds WHERE name=?',(label(args[0]),)).fetchone()
        if not build: raise ValueError('Unknown saved build.')
        name,ship,version=build
        if verb=='/build-delete' and len(args)==1:
            db.execute('DELETE FROM custom_parts WHERE build=?',(name,)); db.execute('DELETE FROM custom_builds WHERE name=?',(name,));return 'Build deleted.'
        if verb=='/build-remove' and len(args)==2:
            db.execute('DELETE FROM custom_parts WHERE build=? AND port=?',(name,label(args[1])));return 'Substitution removed.'
        current=named(kb,'ships',ship)
        if current.get('version')!=version: return 'Build snapshot changed; create a new draft and revalidate each part. No current compatibility inferred.'
        if verb=='/build-set' and len(args)==4:
            _,p,item=fit_record(kb,ship,*args[1:]);db.execute('INSERT OR REPLACE INTO custom_parts VALUES (?,?,?,?)',(name,p['name'],args[2],item['name']));return 'Saved candidate substitution; verify full build in game.'
        if verb=='/build-show' and len(args)==1:
            edits=db.execute('SELECT port,kind,item FROM custom_parts WHERE build=? ORDER BY port',(name,)).fetchall()
            lines=[f'{name}: {ship} ({version})']
            for p,k,i in edits:
                try:fit_record(kb,ship,p,k,i); verdict='basic checks pass'
                except ValueError:verdict='needs revalidation'
                lines.append(f'{p}: {i} ({k}) — {verdict}')
            return '\n'.join(lines)+'\n'+generation_delta(kb,current,edits)
    raise ValueError('Invalid build command arguments.')


GUIDES={'pilot':'Confirm route, landing plan, abort criteria and crew readiness.', 'engineer':'Review power/cooling allocation and repair supplies; use in-game instruments for actual status.', 'gunner':'Confirm assigned turret, target identification and pilot communications.', 'miner':'Agree on scan, extraction, cargo and refinery responsibilities.', 'salvage':'Assign collection and cargo handling; confirm storage and sale plan.', 'medic':'Confirm medical equipment, recovery point and evacuation plan.'}


def journal_event(kb,kind,note):
    if kind not in ('manual','build','disconnect','login','version_identifier'): raise ValueError('Invalid journal event kind.')
    note=str(note).strip()
    if not note or len(note)>500 or any(ord(c)<32 for c in note):raise ValueError('Journal entry must be 1–500 printable characters.')
    with kb.connect() as db:
        tables(db)
        db.execute('INSERT INTO session_journal(stamp,kind,note) VALUES (?,?,?)',(datetime.now(timezone.utc).isoformat(timespec='seconds'),kind,note))
        db.execute('DELETE FROM session_journal WHERE id NOT IN (SELECT id FROM session_journal ORDER BY id DESC LIMIT 1000)')


def command(kb,verb,args):
    if verb in ('/build-create','/build-set','/build-remove','/build-show','/builds','/build-delete'):return build_command(kb,verb,args)
    if verb=='/combat-model' and len(args)==6:return combat_model(*args)
    if verb=='/profit' and len(args)==7:return profit(*args)
    if verb=='/crew-guide' and len(args)==1:
        role=args[0].lower()
        if role not in GUIDES:raise ValueError('Roles: '+', '.join(GUIDES))
        return role.title()+' coordination checklist: '+GUIDES[role]+' General guidance, not observed crew state.'
    if verb=='/rumor' and len(args)==1:
        row=named(kb,'locations',args[0]);return f'Exploration rumor-style lead: charts mention {row["name"]}{provenance(row)}. Treat this as an imported location lead, not a confirmed discovery, mission or hidden reward.'
    if verb=='/journal-add' and len(args)==1:journal_event(kb,'manual',args[0]);return 'Local journal note saved.'
    if verb in ('/journal','/journal-clear') and not args:
        with kb.connect() as db:
            tables(db)
            if verb=='/journal-clear':db.execute('DELETE FROM session_journal');return 'Session journal cleared.'
            return '\n'.join(f'{eastern.shown(s,True)} [{k}] {n}' for s,k,n in db.execute('SELECT stamp,kind,note FROM session_journal ORDER BY id DESC LIMIT 50')) or 'Journal empty.'
    if verb in ('/combat-model','/profit','/crew-guide','/rumor','/journal-add','/journal','/journal-clear'):raise ValueError('Incorrect arguments; see /help.')
    return None
