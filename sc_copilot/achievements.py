"""Local milestones. Retain event fingerprints and counters, never raw game lines."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import io
import math
from pathlib import Path
import re
import sqlite3
import struct
import wave

from .incident_review import DEATH, STAMP

GOALS = (
    ('First contract', 'wins', 1, 'Successful missions'),
    ('Reliable pilot', 'wins', 10, 'Successful missions'),
    ('Veteran', 'wins', 50, 'Successful missions'),
    ('Prospector', 'mining', 5, 'Successful mining missions'),
    ('Freight regular', 'hauling', 5, 'Successful hauling missions'),
    ('Combat veteran', 'combat', 5, 'Successful combat missions'),
    ('Trailblazer', 'exploration', 5, 'Successful exploration missions'),
    ('Flight recorder', 'trips', 3, 'Direct trips logged'),
    ('Frequent flyer', 'trips', 25, 'Direct trips logged'),
    ('In the black', 'profit', 100000, 'Profit on successful contracts (aUEC)'),
    ('Seven figures', 'profit', 1000000, 'Profit on successful contracts (aUEC)'),
    ('First strike', 'kills', 1, 'Confirmed kills'),
    ('Ace', 'kills', 5, 'Confirmed kills'),
    ('Sharpshooter', 'kills', 25, 'Confirmed kills'),
    ('Centurion', 'kills', 100, 'Confirmed kills'),
)


def mission_event(record):
    if record.get('outcome') != 'Record closed' or not record.get('id'):
        return None
    counts = {}
    if record.get('result') == 'Successful':
        counts['wins'] = 1
        kind = str(record.get('kind')).casefold()
        if kind in ('mining','hauling','combat','exploration'):
            counts[kind] = 1
        income, expense = record.get('revenue'), record.get('expenses')
        if all(type(n) is int and 0 <= n <= 10**12 for n in (income,expense)):
            counts['profit'] = max(0, income-expense)
    if record.get('direct_trip') and record.get('result') != 'Failed':
        counts['trips'] = 1
    return ('mission/' + str(record['id']), counts) if counts else None


class Progress:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self.connect()) as db, db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS seen (digest TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS totals (metric TEXT PRIMARY KEY, amount INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS earned (title TEXT PRIMARY KEY, stamp TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS audio (setting TEXT PRIMARY KEY, value INTEGER NOT NULL);
            ''')

    def connect(self):
        return sqlite3.connect(self.path,timeout=.5)

    def settings(self):
        with closing(self.connect()) as db:
            return {'chime':1,'kill':0,'volume':55, **dict(db.execute('SELECT * FROM audio'))}

    def setting(self, key, value):
        if key not in ('chime','kill','volume') or not 0 <= value <= (100 if key=='volume' else 1):
            raise ValueError('Invalid audio setting')
        with closing(self.connect()) as db, db:
            db.execute('INSERT OR REPLACE INTO audio VALUES (?,?)',(key,int(value)))

    def state(self):
        with closing(self.connect()) as db:
            return dict(db.execute('SELECT * FROM totals')), dict(db.execute('SELECT * FROM earned'))

    def record(self, events):
        unlocked, kills = [], 0
        with closing(self.connect()) as db, db:
            for event in events:
                if not event:
                    continue
                token, changes = event
                digest = sha256(token.encode()).hexdigest()
                if not db.execute('INSERT OR IGNORE INTO seen VALUES (?)',(digest,)).rowcount:
                    continue
                kills += changes.get('kills',0)
                db.executemany('INSERT INTO totals VALUES (?,?) ON CONFLICT(metric) DO UPDATE SET amount=amount+excluded.amount',
                               changes.items())
            totals = dict(db.execute('SELECT * FROM totals'))
            for title, key, goal, _ in GOALS:
                if totals.get(key,0) >= goal:
                    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
                    if db.execute('INSERT OR IGNORE INTO earned VALUES (?,?)',(title,stamp)).rowcount:
                        unlocked.append(title)
        return unlocked, kills


def kill_event(line, handle):
    if len(line)>8192:
        return None
    stamp, victim = STAMP.match(line), DEATH.search(line)
    if not victim or not stamp or victim[1].casefold()==handle:
        return None
    killer = re.search(r"\bkilled by\s+'([^']{1,100})'",line[victim.end():],re.I)
    if killer and killer[1].casefold()==handle:
        return (f'kill/{stamp[1]}/{victim[1].casefold()}/{handle}', {'kills':1})


class KillReader:
    def __init__(self,path,handle):
        self.path = Path(path)
        self.handle = handle.strip().casefold()
        if not re.fullmatch('[a-z0-9_-]{1,64}',self.handle) or self.path.name.lower() != 'game.log':
            raise ValueError('Select Game.log and enter your exact player handle.')
        stat = self.path.stat()
        self.identity = stat.st_dev,stat.st_ino
        self.offset = stat.st_size
        self.partial = b''

    def poll(self):
        stat = self.path.stat()
        if (stat.st_dev,stat.st_ino) != self.identity or stat.st_size < self.offset:
            raise OSError('Log changed. Restart tracking.')
        if stat.st_size == self.offset:
            return []
        with self.path.open('rb') as f:
            if stat.st_size-self.offset > 512*1024:
                self.offset = stat.st_size
                self.partial = b''
                return []
            f.seek(self.offset)
            block = f.read(512*1024)
            self.offset = f.tell()
        lines = (self.partial+block).split(b'\n')
        self.partial = lines.pop()[:8193]
        return [event for line in lines if len(line)<=8192
                and (event:=kill_event(line.decode('utf8','replace'),self.handle))]


def tone(kind):
    # Layered rising major ninth for unlocks, short two-note hit for kills.
    notes, length = ([(0,659.25),(.085,830.61),(.17,987.77),(.265,1479.98)],1.28) if kind=='chime' else ([(0,880),(.038,1320)],.23)
    rate = 44100
    pcm = bytearray()
    for i in range(round(rate*length)):
        sample = 0
        for start, frequency in notes:
            t = i/rate-start
            if t < 0:
                continue
            env = min(1,t/.004)*math.exp(-t*(5 if kind=='chime' else 24))
            phase = math.tau*frequency*t
            sample += env*(math.sin(phase)+.18*math.sin(2.01*phase)+.09*math.sin(3*phase))
        pcm.extend(struct.pack('<h',int(9000*sample*min(1,(length-i/rate)/.04))))
    buffer = io.BytesIO()
    with wave.open(buffer,'wb') as wav:
        wav.setparams((1,2,rate,0,'NONE',''))
        wav.writeframes(pcm)
    return buffer.getvalue()
