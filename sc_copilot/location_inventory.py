"""User-maintained stock by storage location. No game or network access."""
from datetime import datetime, timezone

UNASSIGNED = 'Unassigned'
LIMIT = 1_000_000_000


def label(text):
    value = text.strip()
    if not value or len(value) > 160 or not value.isprintable() or '|' in value:
        raise ValueError('Use a name of 1–160 printable characters without a pipe.')
    return value


def quantity(text):
    if not text.isascii() or not text.isdecimal() or len(text)>10 or int(text)>LIMIT:
        raise ValueError('Use a whole quantity between 0 and 1,000,000,000.')
    return int(text)


def rows(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    result = []
    if 'inventory' in tables:
        result.extend((UNASSIGNED,n,q,'') for n,q in db.execute('SELECT name,quantity FROM inventory'))
    if 'location_inventory' in tables:
        result.extend(db.execute('SELECT place,item,quantity,updated FROM location_inventory'))
    return sorted(result,key=lambda r:(r[0].casefold(),r[1].casefold()))


def save(kb, place, item, count, destination=None):
    place, item = label(place), label(item)
    qty = quantity(str(count))
    if destination is not None:
        destination = label(destination)
        if destination.casefold() == place.casefold() or not qty:
            raise ValueError('Choose a different destination and a positive quantity.')
    with kb.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS inventory (name TEXT PRIMARY KEY COLLATE NOCASE, quantity INTEGER NOT NULL CHECK(quantity>0))')
        db.execute('''CREATE TABLE IF NOT EXISTS location_inventory (
            place TEXT NOT NULL COLLATE NOCASE, item TEXT NOT NULL COLLATE NOCASE,
            quantity INTEGER NOT NULL CHECK(quantity>0), updated TEXT NOT NULL,
            PRIMARY KEY(place,item))''')
        stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

        def current(loc):
            if loc.casefold() == UNASSIGNED.casefold():
                row = db.execute('SELECT quantity FROM inventory WHERE name=?',(item,)).fetchone()
            else:
                row = db.execute('SELECT quantity FROM location_inventory WHERE place=? AND item=?',(loc,item)).fetchone()
            return row[0] if row else 0

        def put(loc, amount):
            if amount > LIMIT:
                raise ValueError('Destination quantity would exceed the limit.')
            if loc.casefold() == UNASSIGNED.casefold():
                if amount:
                    db.execute('INSERT INTO inventory VALUES (?,?) ON CONFLICT(name) DO UPDATE SET quantity=excluded.quantity',(item,amount))
                else:
                    db.execute('DELETE FROM inventory WHERE name=?',(item,))
            elif amount:
                db.execute('''INSERT INTO location_inventory VALUES (?,?,?,?)
                    ON CONFLICT(place,item) DO UPDATE SET quantity=excluded.quantity, updated=excluded.updated''',
                           (loc,item,amount,stamp))
            else:
                db.execute('DELETE FROM location_inventory WHERE place=? AND item=?',(loc,item))

        if destination is None:
            put(place,qty)
        else:
            available = current(place)
            if qty > available:
                raise ValueError('Not enough recorded at the source location.')
            put(place,available-qty)
            put(destination,current(destination)+qty)


def command(kb, action, args):
    place = item = ''
    if action == 'set':
        if len(args) not in (2,3):
            raise ValueError('Use /inventory-set item | quantity | optional location')
        item = args[0]
        save(kb,args[2] if len(args)==3 else UNASSIGNED,item,args[1])
    elif action == 'move':
        if len(args)!=4:
            raise ValueError('Use /inventory-move item | quantity | from | to')
        item,qty,source,dest = args
        save(kb,source,item,qty,dest)
    elif action == 'find' and len(args)==1:
        item = label(args[0])
    elif not action and len(args)<=1:
        place = label(args[0]) if args else ''
    else:
        raise ValueError('Use /inventory [location] or /inventory-find item')
    with kb.connect() as db:
        selected = [r for r in rows(db) if matches_place(r[0],place) and item.casefold() in r[1].casefold()]
    if not selected:
        return 'No matching saved inventory.' if place or action=='find' else 'Inventory is empty for this selection.'
    lines = ['Saved inventory · manual counts']
    last = None
    for loc,n,q,stamp in selected[:100]:
        if last != loc:
            lines.append(loc)
            last = loc
        lines.append(f'  {n}: {q}' + (f' · {stamp}' if stamp else ''))
    if len(selected)>100:
        lines.append(f'Showing 100 of {len(selected)}. Narrow the search or open Inventory by location.')
    return '\n'.join(lines)


def path_parts(place):
    return tuple(part.strip() for part in place.split('/') if part.strip()) or (place,)


def storage_path(ship, compartment, slot=''):
    values = [label(ship),label(compartment)]
    if slot.strip():
        values.append(label(slot))
    if any('/' in v for v in values):
        raise ValueError('Use a separate ship, compartment and slot name without slashes.')
    return label(' / '.join(['Ships', *values]))


def matches_place(place, query):
    normalized = ' '.join(path_parts(place)).casefold()
    return all(token in normalized for token in query.casefold().replace('/',' ').split())
