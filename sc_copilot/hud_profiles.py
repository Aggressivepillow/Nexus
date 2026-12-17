"""Local HUD layout presets. Never store image paths, pixels or readings."""
import sqlite3
from contextlib import closing, contextmanager


class Profiles:
    def __init__(self, path, width, height, ship=""):
        self.path = path
        self.size = width, height
        self.ship = ' '.join(ship.split())
        if len(self.ship)>64 or not self.ship.isprintable():
            raise ValueError('Invalid ship nickname.')
        self.key = self.ship.casefold()

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=0.5)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS regions (
                screen_w INTEGER, screen_h INTEGER, name TEXT COLLATE NOCASE,
                x INTEGER, y INTEGER, w INTEGER, h INTEGER, mode INTEGER,
                PRIMARY KEY(screen_w, screen_h, name))""")
            db.execute("""CREATE TABLE IF NOT EXISTS ship_regions (
                ship TEXT, label TEXT, screen_w INTEGER, screen_h INTEGER,
                name TEXT COLLATE NOCASE, x INTEGER, y INTEGER, w INTEGER, h INTEGER, mode INTEGER,
                PRIMARY KEY(ship, screen_w, screen_h, name))""")
            yield db

    @classmethod
    def ships(cls, path):
        if not path.exists():
            return []
        try:
            with cls(path, 0, 0).connection() as db:
                return [name for name, in db.execute(
                    'SELECT MIN(label) FROM ship_regions GROUP BY ship ORDER BY ship')
                    if isinstance(name,str) and 0<len(name)<=64 and name.isprintable()]
        except sqlite3.Error as exc:
            raise OSError('Cannot read ship profiles.') from exc

    def copy_shared(self):
        if not self.ship:
            raise ValueError('Select a ship first.')
        shared = Profiles(self.path, *self.size).layouts()
        with self.connection() as db:
            db.executemany("""INSERT OR IGNORE INTO ship_regions VALUES (?,?,?,?,?,?,?,?,?,?)""",
                           ((self.key,self.ship,*self.size,name,*values) for name,values in shared.items()))
            return db.total_changes

    def valid(self, name, x, y, w, h, mode):
        return (isinstance(name, str) and 1 <= len(name) <= 48 and name.isprintable()
                and name.strip() == name
                and all(type(n) is int for n in (x, y, w, h, mode))
                and x >= 0 and y >= 0 and w > 0 and h > 0
                and x+w <= self.size[0] and y+h <= self.size[1] and mode in (0, 1, 2))

    def layouts(self):
        if not self.path.exists():
            return {}
        with self.connection() as db:
            if self.ship:
                rows = db.execute("""SELECT name,x,y,w,h,mode FROM ship_regions
                    WHERE ship=? AND screen_w=? AND screen_h=? ORDER BY name""", (self.key,*self.size))
            else:
                rows = db.execute("""SELECT name,x,y,w,h,mode FROM regions
                WHERE screen_w=? AND screen_h=? ORDER BY name""", self.size)
            return {name: tuple(values) for name, *values in rows if self.valid(name, *values)}

    def save(self, name, rect, mode, replace=False):
        if not self.valid(name, *rect, mode):
            raise ValueError('Use a printable name of 1–48 characters and a valid region.')
        with self.connection() as db:
            query = 'INSERT OR REPLACE' if replace else 'INSERT'
            if self.ship:
                db.execute(query + ' INTO ship_regions VALUES (?,?,?,?,?,?,?,?,?,?)',
                           (self.key,self.ship,*self.size,name,*rect,mode))
                return
            db.execute(query + ' INTO regions VALUES (?,?,?,?,?,?,?,?)',
                       (*self.size, name, *rect, mode))

    def delete(self, name):
        with self.connection() as db:
            if self.ship:
                db.execute('DELETE FROM ship_regions WHERE ship=? AND screen_w=? AND screen_h=? AND name=?',
                           (self.key,*self.size,name))
                return
            db.execute('DELETE FROM regions WHERE screen_w=? AND screen_h=? AND name=?',
                       (*self.size, name))
