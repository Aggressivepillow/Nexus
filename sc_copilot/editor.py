"""Snapshot-based graphical build editor backend; no game modifications."""
from .superseded import CURRENT
from collections import Counter
from .advanced import tables, fit_record, build_command
from .gameplay import named, records
from .operations import KINDS, assess_records
from .planning import ports


def names(kb):
    with kb.connect() as db:
        ships = [n for n, c in db.execute("SELECT name, count(*) - sum(instr(body,'\"stats_file\"')>0) FROM records WHERE category='ships' AND "+CURRENT+" GROUP BY name COLLATE NOCASE ORDER BY name COLLATE NOCASE") if c<=1]
        tables(db)
        builds = [n for n, in db.execute('SELECT name FROM custom_builds ORDER BY name')]
    return ships, builds


def editable_leaf(p):
    return (p.get('editable') is True and not p.get('ports') and not p.get('attached_vehicle')
            and not (p.get('editable_children') and 'ports' not in p))


def build_details(kb, build):
    with kb.connect() as db:
        tables(db)
        row = db.execute('SELECT ship,version FROM custom_builds WHERE name=?', (build,)).fetchone()
        edits = dict((p,(k,i)) for p,k,i in db.execute('SELECT port,kind,item FROM custom_parts WHERE build=?', (build,)))
    if row is None: raise ValueError('Unknown build.')
    ship = named(kb,'ships',row[0])
    if ship.get('version') != row[1]: raise ValueError('Snapshot changed; create a new draft.')
    all_ports = list(ports(ship))
    counts = Counter(str(p.get('name','')).casefold() for p in all_ports)
    rows = []
    for p in all_ports:
        name = p.get('name')
        if not isinstance(name,str) or not name or counts[name.casefold()] != 1 or not editable_leaf(p): continue
        kinds = tuple(dict.fromkeys(s['type'] for s in (p.get('compatible_types') or []) if isinstance(s,dict) and s.get('type') in KINDS))
        if kinds: rows.append((name,kinds,edits.get(name)))
    return ship['name'], rows


def candidates(kb, build, port, kind):
    ship_name, rows = build_details(kb,build)
    if not any(n == port and kind in kinds for n,kinds,_ in rows): raise ValueError('Unsupported or ambiguous leaf port.')
    ship = named(kb,'ships',ship_name)
    p = next(p for p in ports(ship) if p.get('name') == port)
    items = records(kb,'items_'+kind)
    counts = Counter(str(i.get('name','')).casefold() for i in items)
    result = []
    for item in items:
        name = item.get('name')
        if not isinstance(name,str) or not name or counts[name.casefold()]!=1 or item.get('ports'): continue
        reasons, unknown = assess_records(ship,p,kind,item)
        if not reasons and not unknown: result.append(name)
    return sorted(result,key=str.casefold)


def change(kb, build, port, kind, item):
    # Recheck on save, even if the editor's candidate list is stale.
    ship, rows = build_details(kb,build)
    if not any(n == port and kind in kinds for n,kinds,_ in rows): raise ValueError('Unsupported leaf port.')
    fit_record(kb,ship,port,kind,item)
    return build_command(kb,'/build-set',[build,port,kind,item])
