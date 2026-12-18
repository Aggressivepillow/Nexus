"""Player-reported installed gear, independent of stock data and draft builds."""
from contextlib import closing
from datetime import datetime, timezone
import sqlite3

from .mission_lifecycle import ledger_for, private_mode
from .mission_recommendations import profile_key

FIELDS = ('Weapons', 'Components', 'Equipment')


def read(ledger, ship):
    key = profile_key(ship)
    if ledger.path is None:
        return getattr(ledger, 'installed_gear', {}).get(key)
    path = ledger.path.with_name('installed-loadouts.sqlite3')
    if not path.exists():
        return None
    try:
        with closing(sqlite3.connect(path, timeout=0.5)) as db:
            return db.execute('SELECT updated, weapons, components, equipment FROM loadouts WHERE ship=?',
                              (key,)).fetchone()
    except sqlite3.Error as exc:
        raise OSError('Cannot read installed loadouts.') from exc


def save(ledger, ship, values):
    key = profile_key(ship)
    if len(values) != len(FIELDS) or any(not isinstance(v, str) or len(v) > 4096 or '\x00' in v for v in values):
        raise ValueError('Use up to 4,096 characters per section.')
    values = tuple(v.strip() for v in values)
    row = (datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'), *values)
    if ledger.path is None:
        if not hasattr(ledger, 'installed_gear'):
            ledger.installed_gear = {}
        if any(values):
            ledger.installed_gear[key] = row
        else:
            ledger.installed_gear.pop(key, None)
        return
    path = ledger.path.with_name('installed-loadouts.sqlite3')
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=0.5)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS loadouts (ship TEXT PRIMARY KEY, updated TEXT NOT NULL, '
                       'weapons TEXT NOT NULL, components TEXT NOT NULL, equipment TEXT NOT NULL)')
            if any(values):
                db.execute('INSERT OR REPLACE INTO loadouts VALUES (?,?,?,?,?)', (key, *row))
            else:
                db.execute('DELETE FROM loadouts WHERE ship=?', (key,))
    except sqlite3.Error as exc:
        raise OSError('Cannot save installed loadout.') from exc


def open_loadout(parent, owner, expected_ship=None):
    from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QMessageBox,
                                   QPlainTextEdit, QVBoxLayout)
    title = 'Installed loadout'
    if private_mode(owner):
        QMessageBox.information(parent, title, 'Unavailable in private mode.')
        return
    ship = owner.hud_history.ship
    if not ship or (expected_ship is not None and ship != expected_ship):
        QMessageBox.information(parent, title, 'Select a named HUD ship and reopen this view.')
        return
    ledger = ledger_for(owner)
    try:
        row = read(ledger, ship)
    except (ValueError, OSError) as exc:
        QMessageBox.warning(parent, title, str(exc))
        return
    dialog = QDialog(parent)
    dialog.setWindowTitle(title + ' · ' + ship)
    layout = QVBoxLayout(dialog)
    note = QLabel('Enter installed items, one per line. Include quantities and slots if useful. '
                  'Check your current gear before accepting a contract.')
    note.setWordWrap(True)
    layout.addWidget(note)
    layout.addWidget(QLabel('Last reported ' + row[0] if row else 'No loadout recorded.'))
    if ledger.path is None:
        layout.addWidget(QLabel('Session only'))
    fields = []
    for index, name in enumerate(FIELDS, 1):
        layout.addWidget(QLabel(name))
        field = QPlainTextEdit()
        field.setAccessibleName(name)
        field.setPlainText(row[index] if row else '')
        field.setReadOnly(expected_ship is not None)
        layout.addWidget(field)
        fields.append(field)

    def commit():
        values = [field.toPlainText() for field in fields]
        if row and not any(v.strip() for v in values):
            if QMessageBox.question(dialog, title, 'Remove this ship’s saved loadout?',
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
        if private_mode(owner) or owner.hud_history.ship != ship:
            dialog.reject()
            return
        try:
            save(ledger, ship, values)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(dialog, title, str(exc))
            return
        dialog.accept()

    button = QDialogButtonBox.StandardButton
    buttons = QDialogButtonBox(button.Close if expected_ship is not None else button.Save | button.Cancel)
    buttons.accepted.connect(commit)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.resize(560, 540)
    dialog.exec()
