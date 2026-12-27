"""Session or ship-specific local history of explicitly confirmed screenshot percentages."""
import sqlite3
from uuid import uuid4
from contextlib import closing, contextmanager
from collections import deque
from datetime import datetime
from . import eastern
from .manual_awareness import LABELS

FIELDS = ('shield_pct', 'hull_pct', 'hydrogen_fuel_pct', 'quantum_fuel_pct')
LIMIT = 100


class ShipStore:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def connection(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path, timeout=0.5)) as db, db:
                db.execute("""CREATE TABLE IF NOT EXISTS reviews (
                    id INTEGER PRIMARY KEY, ship TEXT NOT NULL, label TEXT NOT NULL,
                    confirmed TEXT NOT NULL, shield INTEGER, hull INTEGER,
                    hydrogen INTEGER, quantum INTEGER, session_id TEXT)""")
                if 'session_id' not in {row[1] for row in db.execute('PRAGMA table_info(reviews)')}:
                    db.execute('ALTER TABLE reviews ADD COLUMN session_id TEXT')
                db.execute('CREATE INDEX IF NOT EXISTS by_ship ON reviews(ship,id)')
                yield db
        except (sqlite3.Error, OSError, ValueError, TypeError) as exc:
            raise OSError('Cannot access local ship history.') from exc

    def ships(self):
        if not self.path.exists():
            return []
        with self.connection() as db:
            return [row[0] for row in db.execute(
                'SELECT label FROM reviews WHERE id IN (SELECT max(id) FROM reviews GROUP BY ship) ORDER BY ship')]

    def load(self, name):
        return [(stamp, values) for stamp, values, _ in self.load_sessions(name)]

    def load_sessions(self, name):
        with self.connection() as db:
            rows = db.execute("""SELECT session_id,confirmed,shield,hull,hydrogen,quantum FROM reviews
                WHERE ship=? ORDER BY id DESC LIMIT ?""", (name.casefold(), LIMIT)).fetchall()
            return [(datetime.fromisoformat(stamp), tuple(values), session) for session,stamp,*values in reversed(rows)]

    def append(self, name, stamp, readings, session=None):
        key = name.casefold()
        with self.connection() as db:
            db.execute("""INSERT INTO reviews(ship,label,confirmed,shield,hull,hydrogen,quantum,session_id)
                VALUES(?,?,?,?,?,?,?,?)""", (key, name, stamp.isoformat(), *readings, session))
            db.execute("""DELETE FROM reviews WHERE ship=? AND id NOT IN
                (SELECT id FROM reviews WHERE ship=? ORDER BY id DESC LIMIT ?)""", (key,key,LIMIT))

    def clear(self, name):
        with self.connection() as db:
            db.execute('DELETE FROM reviews WHERE ship=?', (name.casefold(),))


class HudHistory:
    def __init__(self, path=None, ship=''):
        self.ship = ' '.join(ship.split())
        if len(self.ship)>64 or not self.ship.isprintable():
            raise ValueError('Use a ship name or nickname up to 64 characters.')
        self.store = ShipStore(path) if self.ship else None
        if self.ship and path is None:
            raise ValueError('Ship history requires local storage.')
        saved = self.store.load_sessions(self.ship) if self.store else []
        self.entries = deque(((t,v) for t,v,_ in saved), maxlen=LIMIT)
        self.sessions = deque((key for _,_,key in saved), maxlen=LIMIT)
        self.start_session()

    def start_session(self):
        self.session = uuid4().hex

    def clear(self):
        if self.store:
            self.store.clear(self.ship)
        self.entries.clear()
        self.sessions.clear()

    def record(self, values):
        readings = tuple(values.get(key) for key in FIELDS)
        if all(v is None for v in readings):
            return
        if any(v is not None and (type(v) is not int or not 0 <= v <= 100) for v in readings):
            raise ValueError('Invalid HUD percentage.')
        stamp = eastern.now()
        if self.entries and not 0 <= (stamp-self.entries[-1][0]).total_seconds() <= 1800:
            self.start_session()
        if self.store:
            self.store.append(self.ship, stamp, readings, self.session)
        self.entries.append((stamp, readings))
        self.sessions.append(self.session)

    def rows(self):
        previous = [None] * len(FIELDS)
        result = []
        for stamp, readings in self.entries:
            row = [eastern.stamp(stamp, True)]
            for i, value in enumerate(readings):
                if value is None:
                    row.append('—')
                    continue
                change = '' if previous[i] is None else f' ({value-previous[i]:+d} pp)'
                row.append(f'{value}%{change}')
                previous[i] = value
            result.append(row)
        return result[::-1]

    def session_drops(self):
        """Summarize decreases only between adjacent confirmations in a session."""
        groups = []
        previous = None
        for session, (stamp, values) in zip(self.sessions, self.entries):
            if not session:
                previous = None
                continue
            if previous is None or previous[0] != session:
                groups.append([[], [], [], []])
            else:
                for i, (before, after) in enumerate(zip(previous[1], values)):
                    if before is not None and after is not None:
                        groups[-1][i].append(max(0, before-after))
            previous = session, values
        return groups

    def performance(self):
        groups = self.session_drops()
        if not any(any(group) for group in groups):
            return 'Confirm the same gauge in consecutive reviews this session to see performance.'
        def describe(group):
            result = []
            for i, drops in enumerate(group):
                if drops:
                    amount = max(drops) if i < 2 else sum(drops)
                    result.append(f'{LABELS[FIELDS[i]]} {amount} pp')
            return ' · '.join(result) or 'No comparable readings'
        combined = [[drop for group in groups for drop in group[i]] for i in range(4)]
        lines = ['Largest shield and hull drops • Total observed fuel decreases (percentage points)',
                 'Latest session — '+describe(groups[-1])]
        if len(groups)>1:
            lines.extend(['Previous session — '+describe(groups[-2]),
                          f'Across {len(groups)} sessions — '+describe(combined)])
        lines.append('Based on consecutive reviews. Increases and gaps are excluded. Drops cannot establish damage cause or exact consumption.')
        return '\n'.join(lines)

    def summary(self):
        parts = []
        for i, key in enumerate(FIELDS):
            series = [values[i] for _, values in self.entries if values[i] is not None]
            if len(series) >= 2:
                parts.append(f'{LABELS[key]} {series[0]}% → {series[-1]}% ({series[-1]-series[0]:+d} pp)')
        return '   •   '.join(parts) or 'Confirm the same reading twice to compare it.'


def show_history(parent, history):
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QTableWidget,
        QTableWidgetItem, QAbstractItemView, QDialogButtonBox, QHeaderView, QMessageBox)
    dialog = QDialog(parent)
    dialog.setWindowTitle('Screenshot history and trends — '+(history.ship or 'Session only'))
    dialog.resize(970, 520)
    layout = QVBoxLayout(dialog)
    scope = 'for this ship across sessions' if history.ship else 'this session'
    note = QLabel(f'Last {LIMIT} confirmed screenshot reviews {scope}, newest first. '
                  'Times show local confirmation time. Changes compare each field with its previous '
                  'reading in percentage points (pp). Gaps mean no reading. These are historical observations. '
                  'Ship changes, app restarts and gaps over 30 minutes start a new session. Older records without session IDs only contribute to raw trends.')
    note.setWordWrap(True)
    layout.addWidget(note)
    heading = QLabel('Net change from first to last recorded value')
    font = heading.font()
    font.setBold(True)
    heading.setFont(font)
    layout.addWidget(heading)
    summary = QLabel(history.summary())
    summary.setWordWrap(True)
    layout.addWidget(summary)
    performance = QLabel(history.performance())
    performance.setWordWrap(True)
    layout.addWidget(performance)
    rows = history.rows()
    table = QTableWidget(len(rows), len(FIELDS)+1)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setHorizontalHeaderLabels(['Confirmed'] + [LABELS[key] for key in FIELDS])
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
    table.verticalHeader().hide()
    for index, row in enumerate(rows):
        for column, text in enumerate(row):
            table.setItem(index, column, QTableWidgetItem(text))
    layout.addWidget(table)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    clear = buttons.addButton('Clear history', QDialogButtonBox.ButtonRole.ActionRole)
    clear.setEnabled(bool(rows))

    def reset():
        if QMessageBox.question(dialog, 'Clear screenshot history?',
                'Remove this history and keep current HUD readings?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            try:
                history.clear()
            except OSError as exc:
                QMessageBox.warning(dialog,'History unavailable',str(exc))
                return
            table.setRowCount(0)
            summary.setText(history.summary())
            performance.setText(history.performance())
            clear.setEnabled(False)

    clear.clicked.connect(reset)
    layout.addWidget(buttons)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
