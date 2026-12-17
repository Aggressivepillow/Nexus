"""Local HUD layout presets. Never store image paths, pixels or readings."""
import sqlite3
from contextlib import closing, contextmanager


class Profiles:
    def __init__(self, path, width, height):
        self.path = path
        self.size = width, height

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=0.5)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS regions (
                screen_w INTEGER, screen_h INTEGER, name TEXT COLLATE NOCASE,
                x INTEGER, y INTEGER, w INTEGER, h INTEGER, mode INTEGER,
                PRIMARY KEY(screen_w, screen_h, name))""")
            yield db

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
            rows = db.execute("""SELECT name,x,y,w,h,mode FROM regions
                WHERE screen_w=? AND screen_h=? ORDER BY name""", self.size)
            return {name: tuple(values) for name, *values in rows if self.valid(name, *values)}

    def save(self, name, rect, mode, replace=False):
        if not self.valid(name, *rect, mode):
            raise ValueError('Use a printable name of 1–48 characters and a valid region.')
        with self.connection() as db:
            query = 'INSERT OR REPLACE' if replace else 'INSERT'
            db.execute(query + ' INTO regions VALUES (?,?,?,?,?,?,?,?)',
                       (*self.size, name, *rect, mode))

    def delete(self, name):
        with self.connection() as db:
            db.execute('DELETE FROM regions WHERE screen_w=? AND screen_h=? AND name=?',
                       (*self.size, name))
