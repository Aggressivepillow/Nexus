"""Session or ship-specific local history of explicitly confirmed screenshot percentages."""
import sqlite3
from contextlib import closing, contextmanager
from collections import deque
from datetime import datetime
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
                    hydrogen INTEGER, quantum INTEGER)""")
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
        with self.connection() as db:
            rows = db.execute("""SELECT confirmed,shield,hull,hydrogen,quantum FROM reviews
                WHERE ship=? ORDER BY id DESC LIMIT ?""", (name.casefold(), LIMIT)).fetchall()
            return [(datetime.fromisoformat(stamp), tuple(values)) for stamp,*values in reversed(rows)]

    def append(self, name, stamp, readings):
        key = name.casefold()
        with self.connection() as db:
            db.execute("""INSERT INTO reviews(ship,label,confirmed,shield,hull,hydrogen,quantum)
                VALUES(?,?,?,?,?,?,?)""", (key, name, stamp.isoformat(), *readings))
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
        self.entries = deque(self.store.load(self.ship) if self.store else (), maxlen=LIMIT)

    def clear(self):
        if self.store:
            self.store.clear(self.ship)
        self.entries.clear()

    def record(self, values):
        readings = tuple(values.get(key) for key in FIELDS)
        if all(v is None for v in readings):
            return
        if any(v is not None and (type(v) is not int or not 0 <= v <= 100) for v in readings):
            raise ValueError('Invalid HUD percentage.')
        stamp = datetime.now()
        if self.store:
            self.store.append(self.ship, stamp, readings)
        self.entries.append((stamp, readings))

    def rows(self):
        previous = [None] * len(FIELDS)
        result = []
        for stamp, readings in self.entries:
            row = [stamp.strftime('%Y-%m-%d %H:%M:%S')]
            for i, value in enumerate(readings):
                if value is None:
                    row.append('—')
                    continue
                change = '' if previous[i] is None else f' ({value-previous[i]:+d} pp)'
                row.append(f'{value}%{change}')
                previous[i] = value
            result.append(row)
        return result[::-1]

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
                  'Only confirmed percentages and confirmation times are tracked for each ship.')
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
            clear.setEnabled(False)

    clear.clicked.connect(reset)
    layout.addWidget(buttons)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
