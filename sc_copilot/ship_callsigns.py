"""Local, case-insensitive voice names for saved HUD ships."""
from contextlib import closing, contextmanager
import sqlite3

from .ship_aliases import aliases


@contextmanager
def connection(data):
    try:
        data.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(data/'ship-callsigns.sqlite3', timeout=0.5)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS callsigns(
                phrase TEXT PRIMARY KEY, label TEXT NOT NULL, ship TEXT NOT NULL, name TEXT NOT NULL)""")
            yield db
    except sqlite3.IntegrityError as exc:
        raise ValueError('A callsign is already assigned to another ship.') from exc
    except sqlite3.Error as exc:
        raise OSError('Cannot access local callsigns.') from exc


def read(data):
    if not (data/'ship-callsigns.sqlite3').exists():
        return {}
    with connection(data) as db:
        return {phrase: (label, name) for phrase,label,name in
                db.execute('SELECT phrase,label,name FROM callsigns ORDER BY phrase')}


def replace(data, ship, lines, names):
    if not ship or len(ship)>64 or not ship.isprintable():
        raise ValueError('Select a HUD ship first.')
    reserved = aliases([*names, ship])
    values = {}
    for line in lines.splitlines():
        label = ' '.join(line.split())
        if not label:
            continue
        phrase = label.casefold()
        if (len(phrase)>48 or not any(c.isalnum() for c in phrase)
                or not all(c.isalnum() or c in " -_'" for c in phrase)):
            raise ValueError('Use up to 48 letters, numbers, spaces, hyphens, underscores or apostrophes per callsign.')
        if phrase in reserved or phrase in values:
            raise ValueError('Choose distinct callsigns that differ from saved ship names and their short forms.')
        values[phrase] = label
    with connection(data) as db:
        db.execute('DELETE FROM callsigns WHERE ship=?', (ship.casefold(),))
        db.executemany('INSERT INTO callsigns VALUES (?,?,?,?)',
                       ((phrase,label,ship.casefold(),ship) for phrase,label in values.items()))


def matches(names, callsigns, phrase):
    choices = aliases(names).get(phrase, set())
    if phrase in callsigns:
        target = callsigns[phrase][1]
        # A ship saved later may share the callsign. Never guess between them.
        choices.add(next((n for n in names if n.casefold()==target.casefold()),target))
    return choices
