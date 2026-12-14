"""Auditable local planning extensions. Never infer live game state."""
import hashlib
import json
import re
import time
from collections import Counter, defaultdict
from .operations import label, number
from .gameplay import at, named, numeric, provenance

HELP = ('/knowledge-audit; /refresh-plan patch; /mission-add name | reward | minutes | faction; '
        '/mission-state ID | planned/active/completed/failed/cancelled; /mission-board; /progress; '
        '/simulate-build name | shields/quantum | power demand delta | cooling demand delta; '
        '/recommend; /community-status')


def audit(kb):
    """Stream rows; compare canonical bodies without rewriting originals."""
    counts=Counter(); versions=defaultdict(Counter); ids=defaultdict(set); exact=Counter(); names=defaultdict(set); missing=Counter(); category_mismatch=Counter()
    with kb.connect() as db:
        for cat,name,body,source,version in db.execute('SELECT category,name,body,source,version FROM records'):
            counts[cat]+=1; versions[cat][version]+=1
            row=json.loads(body)
            digest=hashlib.sha256(json.dumps(row,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
            exact[(cat,digest)]+=1
            uid=row.get('uuid') or row.get('id')
            if isinstance(uid,(str,int)) and not isinstance(uid,bool) and str(uid):
                ids[(cat,version,str(uid))].add(digest); names[(cat,version,name.casefold())].add(str(uid))
            else:missing[cat]+=1
            if cat.startswith('items_') and row.get('type') and row['type']!=cat[6:]:category_mismatch[cat]+=1
    conflicts=Counter(cat for (cat,_,_),values in ids.items() if len(values)>1)
    collisions=Counter(cat for (cat,_,_),values in names.items() if len(values)>1)
    duplicate=Counter()
    for (cat,_),n in exact.items():duplicate[cat]+=n-1
    return {'total':sum(counts.values()),'categories':len(counts),'exact_duplicate_rows':sum(duplicate.values()),'conflicting_id_groups':sum(conflicts.values()),'name_collision_groups':sum(collisions.values()),'missing_identity':sum(missing.values()),'category_type_mismatch':sum(category_mismatch.values()),'by_category':[{ 'category':c,'count':counts[c],'versions':dict(versions[c]),'exact_duplicates':duplicate[c],'identity_conflicts':conflicts[c],'name_collisions':collisions[c],'missing_identity':missing[c],'type_mismatch':category_mismatch[c]} for c in sorted(counts)]}


def audit_text(kb):
    a=audit(kb)
    return '\n'.join(['Non-destructive knowledge audit; identical rows are reconciliation candidates, not automatically removed. Name collisions are not necessarily duplicate entities.',*(f'{k}: {v}' for k,v in a.items() if k!='by_category'),*(f"{r['category']}: {r['count']} rows; versions {', '.join(str(v) for v in r['versions'])}; duplicate rows {r['exact_duplicates']}; identity conflicts {r['identity_conflicts']}; name collisions {r['name_collisions']}; missing IDs {r['missing_identity']}; type mismatches {r['type_mismatch']}" for r in a['by_category'])])


def refresh_plan(kb,patch):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.\-]{0,79}',patch):raise ValueError('Enter exact provider version code.')
    with kb.connect() as db: groups=db.execute('SELECT category,version,count(*) FROM records GROUP BY category,version ORDER BY category,version').fetchall()
    versions=defaultdict(set)
    for c,v,_ in groups:versions[c].add(v)
    candidates=[c for c,vs in versions.items() if vs!={patch} and (c in ('ships','missions','locations') or re.fullmatch(r'items_[A-Za-z0-9_]{1,80}',c))]
    unsupported=[c for c,vs in versions.items() if vs!={patch} and c not in candidates]
    return '\n'.join([f'Reviewed refresh plan for {patch}. No network request or database changes.',*(f'Batch {i//10+1}: '+', '.join(candidates[i:i+10]) for i in range(0,len(candidates),10)), 'Requires manual validated source/adapter: '+(', '.join(unsupported) or 'none'), 'Generate and review each batch via Diagnostics → Export Wiki category patch update. Validate completeness and source schema before applying.'])


def mission_tables(db):
    db.execute("CREATE TABLE IF NOT EXISTS mission_board (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, reward REAL NOT NULL, minutes REAL NOT NULL, faction TEXT NOT NULL, state TEXT NOT NULL, created REAL NOT NULL, changed REAL NOT NULL)")


def mission_transitions(state):
    return {'planned':('active','cancelled'),'active':('completed','failed','cancelled')}.get(state,())


def mission_board(kb,verb,args):
    with kb.connect() as db:
        mission_tables(db)
        if verb=='/mission-add' and len(args)==4:
            if db.execute('SELECT count(*) FROM mission_board').fetchone()[0]>=1000:raise ValueError('Mission board limit reached.')
            name,reward,minutes,faction=args; now=time.time()
            cur=db.execute('INSERT INTO mission_board(name,reward,minutes,faction,state,created,changed) VALUES (?,?,?,?,?,?,?)',(label(name),number(reward,0,1e12),number(minutes,0.01,10080),label(faction),'planned',now,now))
            return f'Saved manual mission #{cur.lastrowid} as planned.'
        if verb=='/mission-state' and len(args)==2:
            ident=int(args[0]); state=args[1]
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT state FROM mission_board WHERE id=?',(ident,)).fetchone()
            if not row:raise ValueError('Unknown mission ID.')
            if state not in mission_transitions(row[0]):raise ValueError('Invalid mission state transition.')
            db.execute('UPDATE mission_board SET state=?,changed=? WHERE id=?',(state,time.time(),ident));return f'Mission #{ident}: {state} (player declared).'
        if args:raise ValueError('Invalid mission board arguments.')
        rows=db.execute('SELECT id,name,reward,minutes,faction,state FROM mission_board ORDER BY id DESC').fetchall()
        if verb=='/progress':
            states=Counter(r[5] for r in rows); completed=[r for r in rows if r[5]=='completed']; total=sum(r[2] for r in completed)
            return 'Manual progression, not RSI account data. '+', '.join(f'{s}: {states[s]}' for s in ('planned','active','completed','failed','cancelled'))+f'. Completed estimated rewards: {total:,.2f} aUEC (not confirmed paid).'
        return 'Player-managed mission board (not live availability):\n'+('\n'.join(f'#{i} [{s}] {n} — {r:,.0f} estimated aUEC, {m:g} min, {f}' for i,n,r,m,f,s in rows[:100]) or 'No missions recorded.')


def simulate_build(kb,name,state,power_delta,cooling_delta):
    from .advanced import tables, fit_record
    from .gameplay import records
    if state not in ('shields','quantum'):raise ValueError('Choose shields or quantum snapshot state.')
    demands={'power':number(power_delta,-1e6,1e6),'cooling':number(cooling_delta,-1e6,1e6)}
    with kb.connect() as db:
        tables(db); build=db.execute('SELECT ship,version FROM custom_builds WHERE name=?',(label(name),)).fetchone()
        edits=db.execute('SELECT port,kind,item FROM custom_parts WHERE build=?',(name,)).fetchall()
    if not build:raise ValueError('Unknown build.')
    ship=named(kb,'ships',build[0]); version=build[1]
    if ship.get('version')!=version:raise ValueError('Build version changed; revalidate first.')
    generation={'power':at(ship,'power','generation_segments'),'cooling':at(ship,'cooling','generation_segments')}
    for port,kind,item in edits:
        _,p,new=fit_record(kb,ship['name'],port,kind,item)
        if kind not in ('PowerPlant','Cooler'):continue
        resource,path=('power',('power_plant','power_segment_generation')) if kind=='PowerPlant' else ('cooling',('cooler','coolant_segment_generation'))
        old=[r for r in records(kb,'items_'+kind) if r.get('uuid')==p.get('equipped_item_uuid') and r.get('version')==version and p.get('equipped_item_uuid')]
        if len(old)!=1 or not all(numeric(x) and x>=0 for x in (generation[resource],at(old[0],*path),at(new,*path))):generation[resource]=None
        else:generation[resource]+=at(new,*path)-at(old[0],*path)
    lines=[f'{name}: scenario for {ship["name"]}, {state} state{provenance(ship)}. User supplies TOTAL demand delta relative to stock, including all substitutions.']
    for resource in generation:
        stock=at(ship,resource,'used_segments_'+state); gen=generation[resource]
        if not numeric(stock) or not numeric(gen) or stock<0 or gen<0 or stock+demands[resource]<0:lines.append(f'{resource}: unknown or invalid budget');continue
        demand=stock+demands[resource]; margin=gen-demand
        lines.append(f'{resource}: generation {gen:g}; scenario demand {demand:g}; margin {margin:+.2f} segments ({"shortfall" if margin<0 else "nonnegative"})')
    return '\n'.join(lines+['Static scenario only: no network topology, allocation, thermal dynamics, automatic demand inference or in-game fit proof.'])


def recommend(kb,include_registers=True):
    from .intelligence import preferences
    p=preferences(kb); lines=['Local recommendations based on your declarations, not observed game state.']
    with kb.connect() as db:
        mission_tables(db)
        active=db.execute("SELECT name FROM mission_board WHERE state='active' ORDER BY changed DESC LIMIT 5").fetchall()
        planned=db.execute("SELECT name FROM mission_board WHERE state='planned' ORDER BY created LIMIT 5").fetchall()
    if active:lines.append('Review active mission objectives: '+', '.join(n for n, in active))
    elif planned:lines.append('Review planned missions: '+', '.join(n for n, in planned))
    if include_registers:
        from .operational_context import snapshot
        active_expeditions=[e for e in snapshot(kb)['expeditions'] if e['state']=='active']
        for e in active_expeditions:
            lines.append(f"Active manual expedition {e['name']}: review step {e['confirmed_steps']+1}; planned action {e['next_planned_action'] or 'unknown'}. Verify actual conditions before confirming.")
    if include_registers and p.get('ship') and p.get('goal'):
        from .ship_advisor import readiness,ROLES
        words=set(re.findall(r'[a-z]+',p['goal'].casefold()))
        roles=[r for r in ROLES if r in words]
        if 'trade' in words or 'trading' in words:roles=list(dict.fromkeys(roles+['hauling']))
        if len(roles)==1:
            try:lines.append(readiness(kb,p['ship'],roles[0]))
            except ValueError:lines.append('Role-specific ship readiness unavailable: verify declared ship and snapshot identity.')
        elif len(roles)>1:lines.append('Multiple goal roles declared; choose one before comparing ship readiness.')
    if include_registers and p.get('ship'):
        from .fleet_tools import command
        try:lines.append(command(kb,'/maintenance',[p['ship']]))
        except ValueError:lines.append('Declared ship is not uniquely matched.')
    if include_registers and p.get('location'):
        from .fleet_tools import command
        try:lines.append(command(kb,'/threats',[p['location']]))
        except ValueError:lines.append('Declared location is not uniquely matched.')
    return '\n'.join(lines)


def command(kb,verb,args):
    if verb=='/knowledge-audit' and not args:return audit_text(kb)
    if verb=='/refresh-plan' and len(args)==1:return refresh_plan(kb,args[0])
    if verb in ('/mission-add','/mission-state','/mission-board','/progress'):return mission_board(kb,verb,args)
    if verb=='/simulate-build' and len(args)==4:return simulate_build(kb,*args)
    if verb=='/recommend' and not args:return recommend(kb)
    if verb=='/community-status' and not args:return 'UEX: explicit /prices and /market-spread lookups; community observations, not guaranteed live. Wiki: reviewed category refresh. Crew: local and encrypted file exchange. UEX quotes can be cached explicitly for offline estimates. No external threat feed or automatic upload. Verify provider terms and current availability.'
    return None


def export_exact_duplicates(kb,category,destination):
    """Generate a review delta that removes only byte-equivalent JSON objects."""
    from pathlib import Path
    from .delta import fingerprint,LIMIT
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',category):raise ValueError('Invalid category.')
    path=Path(destination); seen=set(); rows=[]; removed=0; size=0
    with kb.connect() as db:
        db.execute('BEGIN'); baseline=fingerprint(db,category)
        for body, in db.execute('SELECT body FROM records WHERE category=? ORDER BY body',(category,)):
            row=json.loads(body); canonical=json.dumps(row,sort_keys=True,ensure_ascii=False,separators=(',',':'))
            if canonical in seen:removed+=1;continue
            size+=len(canonical.encode('utf-8'))
            if size>LIMIT:raise ValueError('Category too large for reviewed delta.')
            seen.add(canonical); rows.append(row)
    if not removed:return 'No identical JSON duplicates; no file created. Conflicting identities remain unchanged.'
    raw=json.dumps({'format':'sc-copilot-category-delta-v1','categories':{category:{'base_sha256':baseline,'records':rows}}},ensure_ascii=False).encode('utf-8')
    if len(raw)>LIMIT:raise ValueError('Category too large for reviewed delta.')
    with path.open('xb') as f:
        try:f.write(raw)
        except OSError:
            f.close();path.unlink(missing_ok=True);raise
    return f'Review delta: {removed} identical rows removed in proposal; {len(rows)} retained. SHA-256: {hashlib.sha256(raw).hexdigest()}. Original database unchanged; conflicts and different versions preserved.'


def local_notices(kb,now=None):
    """Deduplicatable reminders from manual records only; no new observations inferred."""
    from .intelligence import preferences
    from .fleet_tools import tables
    from .player_tools import player_records
    now=time.time() if now is None else now; p=preferences(kb); notices={}
    with kb.connect() as db:
        tables(db)
        if p.get('ship'):
            for c,v,h,t in db.execute('SELECT component,percent,threshold,observed FROM conditions WHERE ship=? AND percent<=threshold ORDER BY percent,component LIMIT 20',(p['ship'],)):
                notices[f'condition:{p["ship"]}:{c}:{t}']=f'Manual condition reminder: {c} was recorded at {v:g}%, threshold {h:g}%. Verify current condition.'
        if p.get('location'):
            for level,note,t in db.execute('SELECT level,note,observed FROM threat_reports WHERE location=? AND expires>? AND level IN (\'medium\',\'high\')',(p['location'],now)):
                notices[f'threat:{p["location"]}:{t}']=f'Unexpired player-entered {level} location concern at {p["location"]}. Verify current conditions.'
    for n,v in player_records(kb,'claim'):
        try:due=float(v)
        except ValueError:continue
        if numeric(due) and due<=now: notices[f'claim:{n}:{due}']=f'Manual claim estimate reached for {n}. Check in-game claim status.'
    from .hangar_availability import expiry_notices
    notices.update(expiry_notices(kb,p.get('ship',''),now=now))
    from .exploration import survey_notices
    notices.update(survey_notices(kb,p))
    from .expedition_register import notices as expedition_notices
    notices.update(expedition_notices(kb))
    with kb.connect() as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mission_board'").fetchone():
            for ident,title,changed in db.execute("SELECT id,name,changed FROM mission_board WHERE state='active' ORDER BY changed DESC,id DESC LIMIT 5"):
                notices[f'mission:{ident}:{changed}']=f'Active manual mission reminder: {title[:100]}. Review objectives and confirm current eligibility in game.'
    from .notice_policy import prioritized
    return prioritized(notices)
