"""Offline planning with explicit player-provided edges and prerequisites.

Never treats a manual plan or snapshot as current ship telemetry.
"""
import heapq
import math
from .gameplay import at, named, numeric, provenance
from .planning import ports

KINDS = ('WeaponGun', 'Shield', 'Cooler', 'PowerPlant', 'QuantumDrive', 'WeaponMining', 'SalvageHead', 'Turret', 'MissileLauncher', 'BombLauncher')
HELP = ('/resources ship; /check-fit ship | port | component type | component name; '
        '/leg-set origin | destination | minutes; /leg-set origin | destination | km | scm or quantum; /leg-remove origin | destination | distance; /leg-remove origin | destination; /legs; /navigate origin | destination; '
        '/task-set name | minutes | net UEC | prerequisite (optional); /task-remove name; /tasks; /itinerary minutes; '
        '/crew-set role | player; /crew; /crew-remove role; /explore location')


def label(value):
    value = value.strip()
    if not 1 <= len(value) <= 100 or any(ord(c) < 32 for c in value):
        raise ValueError('Name must be 1–100 printable characters.')
    return value


def number(value, minimum, maximum):
    result = float(value)
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ValueError(f'Enter a finite number from {minimum} to {maximum}.')
    return result


def resource_audit(kb, name):
    ship = named(kb, 'ships', name)
    lines = [f"{ship['name']} stock snapshot resource audit{provenance(ship)}"]
    for resource in ('power', 'cooling'):
        generation = at(ship, resource, 'generation_segments')
        for state in ('shields', 'quantum'):
            demand = at(ship, resource, 'used_segments_' + state)
            if not all(numeric(n) and n >= 0 for n in (generation, demand)):
                lines.append(f'{resource} / {state}: unknown (missing or invalid snapshot fields)')
            else:
                headroom = generation - demand
                lines.append(f'{resource} / {state}: generation {generation:g}, reported usage {demand:g}, margin {headroom:+.2f} segments ({"shortfall" if headroom < 0 else "nonnegative"})')
    lines.append('Stock snapshot arithmetic only; demand exceeding generation may reflect in-game allocation priorities. Not live power allocation or proof of a valid build.')
    return '\n'.join(lines)


def fit_assessment(kb, ship_name, port_name, kind, item_name):
    if kind not in KINDS: raise ValueError('Unsupported component type. Choose '+', '.join(KINDS))
    ship, item = named(kb, 'ships', ship_name), named(kb, 'items_'+kind, item_name)
    matched = [p for p in ports(ship) if str(p.get('name')).casefold() == port_name.casefold()]
    if len(matched) != 1: raise ValueError('Port not found or ambiguous; use /loadout and exact port name.')
    port = matched[0]
    reasons, unknown = assess_records(ship, port, kind, item)
    return ship, port, item, reasons, unknown


def exact_patch(row):
    """Require a nonempty, consistent explicit version for equipment checks."""
    version=row.get('version')
    alternate=row.get('game_version')
    return (isinstance(version,str) and bool(version.strip()) and version==version.strip()
            and version.casefold()!='unknown' and (alternate is None or alternate==version))


def assess_records(ship, port, kind, item):
    reasons, unknown = [], []
    if port.get('editable') is not True: reasons.append('port not declared editable')
    lo, hi, size = at(port, 'sizes', 'min'), at(port, 'sizes', 'max'), item.get('size')
    if not all(numeric(n) and n >= 0 for n in (lo, hi, size)) or lo > hi: unknown.append('size bounds')
    elif not lo <= size <= hi: reasons.append('size outside bounds')
    specs = port.get('compatible_types')
    if not isinstance(specs, list) or not specs: unknown.append('compatible types')
    elif not any(isinstance(s, dict) and s.get('type') == kind and (not s.get('sub_types') or item.get('sub_type') in s['sub_types']) for s in specs): reasons.append('type/subtype mismatch')
    if item.get('type') != kind: reasons.append('item type mismatch')
    if not exact_patch(ship) or not exact_patch(item): unknown.append('patch')
    elif ship['version'] != item['version']: reasons.append('snapshot patch mismatch')
    tags, required = port.get('port_tags'), item.get('required_tags')
    if not isinstance(required, list) or not all(isinstance(t,str) for t in required): unknown.append('item required tags')
    elif required:
        if not isinstance(tags,list) or not all(isinstance(t,str) for t in tags): unknown.append('port tags')
        elif not set(required) <= set(tags): reasons.append('required item tag absent')
    if port.get('required_tags'): unknown.append('bespoke port requirements')
    return reasons, unknown

def check_fit(kb, ship_name, port_name, kind, item_name):
    ship, port, item, reasons, unknown = fit_assessment(kb, ship_name, port_name, kind, item_name)
    result = 'Rejected by snapshot checks: '+', '.join(reasons) if reasons else ('Undetermined: '+', '.join(unknown) if unknown else 'Passes basic documented checks; candidate only')
    return f'{ship_name} / {port_name} / {item_name}: {result}. {provenance(item)}\nNot a fit guarantee. Mount hierarchy, resource allocation, availability and live patch require verification.'


def shortest_path(edges, start, end):
    graph = {}
    for a, b, weight in edges:
        graph.setdefault(a, []).append((b, weight))
    pending = [(0, start, (start,))]
    best = {start: 0}
    while pending:
        cost, node, path = heapq.heappop(pending)
        if cost != best[node]: continue
        if node == end: return cost, path
        for next_node, weight in graph.get(node, []):
            total = cost + weight
            if total < best.get(next_node, math.inf):
                best[next_node] = total
                heapq.heappush(pending, (total, next_node, path+(next_node,)))
    return None


def schedule(tasks, budget):
    """Greedy feasible itinerary, not optimal; dependencies are player-defined."""
    completed, ordered = set(), []
    remaining = budget
    while True:
        ready = [t for t in tasks if t[0] not in completed and (not t[3] or t[3] in completed) and t[1] <= remaining]
        if not ready: break
        task = min(ready, key=lambda t: (-t[2]/t[1], t[0]))
        ordered.append(task); completed.add(task[0]); remaining -= task[1]
    return ordered, [t[0] for t in tasks if t[0] not in completed], remaining


def tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS plan_legs (origin TEXT, destination TEXT, minutes REAL NOT NULL, PRIMARY KEY(origin,destination))')
    db.execute('CREATE TABLE IF NOT EXISTS plan_tasks (name TEXT PRIMARY KEY, minutes REAL NOT NULL, reward REAL NOT NULL, prerequisite TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS plan_crew (role TEXT PRIMARY KEY, player TEXT NOT NULL)')


def manual_plan(kb, verb, args):
    with kb.connect() as db:
        tables(db)
        if (verb == '/leg-set' and len(args)==4) or (verb == '/leg-remove' and len(args)==3 and args[2]=='distance'):
            left, right = (named(kb,'locations',label(n)) for n in args[:2])
            if not exact_patch(left) or not exact_patch(right) or left['version'] != right['version']:
                raise ValueError('Choose two locations from the same recorded patch.')
            key = left['version'],left['name'],right['name']
            if key[1] == key[2]:
                raise ValueError('Choose different locations.')
            db.execute('CREATE TABLE IF NOT EXISTS plan_distances (version TEXT, origin TEXT, destination TEXT, mode TEXT, km REAL, PRIMARY KEY(version,origin,destination))')
            if verb == '/leg-remove':
                db.execute('DELETE FROM plan_distances WHERE version=? AND origin=? AND destination=?',key)
                return 'Removed matching directed distance if present.'
            mode = args[3].strip().lower()
            if mode not in ('scm','quantum'):
                raise ValueError('Choose scm or quantum.')
            db.execute('INSERT OR REPLACE INTO plan_distances VALUES (?,?,?,?,?)', (*key,mode,number(args[2],0.001,1e12)))
            return 'Saved directed shopping distance. Estimates require a matching ship speed. Saved times take priority.'
        if verb == '/leg-set' and len(args)==3:
            a,b=map(label,args[:2]); m=number(args[2],0.01,1440)
            if a==b: raise ValueError('Origin and destination must differ.')
            for n in (a,b): named(kb,'locations',n)
            # Preserve canonical names even if the player used different case.
            a,b=(named(kb,'locations',n)['name'] for n in (a,b))
            if a==b: raise ValueError('Origin and destination must differ.')
            if db.execute('SELECT count(*) FROM plan_legs').fetchone()[0]>=2000 and not db.execute('SELECT 1 FROM plan_legs WHERE origin=? AND destination=?',(a,b)).fetchone(): raise ValueError('Route graph limit reached.')
            db.execute('INSERT OR REPLACE INTO plan_legs VALUES (?,?,?)',(a,b,m))
            return 'Saved player-entered directed leg; reverse not inferred.'
        if verb == '/leg-remove' and len(args)==2:
            db.execute('DELETE FROM plan_legs WHERE origin=? COLLATE NOCASE AND destination=? COLLATE NOCASE',tuple(map(label,args))); return 'Matching directed leg removed.'
        if verb in ('/legs','/navigate'):
            edges=db.execute('SELECT origin,destination,minutes FROM plan_legs ORDER BY origin,destination').fetchall()
            if verb=='/legs' and not args:
                lines = ['Player-entered legs (not game verified):']
                lines.extend(f'{a} → {b}: {m:g} min' for a,b,m in edges)
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='plan_distances'").fetchone():
                    lines.extend(f'{a} → {b}: {km:g} km · {mode} · {version} · shopping'
                                 for version,a,b,mode,km in db.execute('SELECT * FROM plan_distances ORDER BY version,origin,destination'))
                return '\n'.join(lines)
            if verb=='/navigate' and len(args)==2:
                a,b=(named(kb,'locations',label(n))['name'] for n in args)
                result=shortest_path(edges,a,b)
                if result is None: return 'No connected directed route in your manual graph; verify in starmap.'
                cost,path=result
                return ' → '.join(path)+f': {cost:g} min, based only on your entered leg times. No live feasibility or fuel guarantee.'
        if verb=='/task-set' and len(args) in (3,4):
            name=label(args[0]); minutes=number(args[1],0.01,1440); reward=number(args[2],-1e12,1e12); pre=label(args[3]) if len(args)==4 and args[3] else ''
            if name==pre: raise ValueError('Self-dependency is invalid.')
            if db.execute('SELECT count(*) FROM plan_tasks').fetchone()[0]>=100 and not db.execute('SELECT 1 FROM plan_tasks WHERE name=?',(name,)).fetchone(): raise ValueError('Task limit reached.')
            db.execute('INSERT OR REPLACE INTO plan_tasks VALUES (?,?,?,?)',(name,minutes,reward,pre)); return 'Saved manual task. Include travel and costs in your estimates.'
        if verb=='/task-remove' and len(args)==1:
            db.execute('DELETE FROM plan_tasks WHERE name=?',(label(args[0]),));return 'Task removed; dependent tasks remain blocked until prerequisite exists.'
        if verb in ('/tasks','/itinerary'):
            tasks=db.execute('SELECT * FROM plan_tasks ORDER BY name').fetchall()
            if verb=='/tasks' and not args: return 'Manual tasks:\n'+'\n'.join(f'{n}: {m:g} min; {r:g} UEC net; requires {p or "none"}' for n,m,r,p in tasks)
            if verb=='/itinerary' and len(args)==1:
                budget=number(args[0],0.01,1440); ordered,blocked,left=schedule(tasks,budget)
                return 'Greedy manual itinerary (not optimal or live):\n'+'\n'.join(f'{i}. {n}: {m:g} min; {r:g} UEC' for i,(n,m,r,p) in enumerate(ordered,1))+f'\nTotal net estimate: {sum(t[2] for t in ordered):g} UEC; time remaining: {left:g} min.\nUnscheduled (budget/dependency): '+(', '.join(blocked) or 'none')
        if verb=='/crew-set' and len(args)==2:
            db.execute('CREATE TABLE IF NOT EXISTS crew_readiness (role TEXT PRIMARY KEY, player TEXT NOT NULL, state TEXT NOT NULL, observed REAL NOT NULL)')
            db.execute('DELETE FROM crew_readiness WHERE role=?',(label(args[0]),))
            db.execute('INSERT OR REPLACE INTO plan_crew VALUES (?,?)',tuple(map(label,args)));return 'Saved local crew assignment; no shared session or automatic invitation.'
        if verb=='/crew-remove' and len(args)==1:
            db.execute('CREATE TABLE IF NOT EXISTS crew_readiness (role TEXT PRIMARY KEY, player TEXT NOT NULL, state TEXT NOT NULL, observed REAL NOT NULL)')
            db.execute('DELETE FROM crew_readiness WHERE role=?',(label(args[0]),))
            db.execute('DELETE FROM plan_crew WHERE role=?',(label(args[0]),));return 'Crew assignment removed.'
        if verb=='/crew' and not args: return 'Local crew assignments:\n'+'\n'.join(f'{r}: {p}' for r,p in db.execute('SELECT * FROM plan_crew ORDER BY role'))
    return HELP


def command(kb, verb, args):
    if verb=='/resources' and len(args)==1: return resource_audit(kb,args[0])
    if verb=='/check-fit' and len(args)==4: return check_fit(kb,*args)
    if verb=='/explore' and len(args)==1:
        row=named(kb,'locations',args[0]); return f"Exploration lead: {row['name']}{provenance(row)}\nParent: {at(row,'parent','name') or 'unknown'}. Resources recorded: {row.get('has_resources')}. Quantum travel field: {row.get('quantum_travel')}.\nSnapshot lead, not a confirmed discovery or route. Verify in game."
    if verb in ('/leg-set','/leg-remove','/legs','/navigate','/task-set','/task-remove','/tasks','/itinerary','/crew-set','/crew-remove','/crew'):return manual_plan(kb,verb,args)
    return None
