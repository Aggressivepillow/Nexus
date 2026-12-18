"""Learn directed travel times only from player-confirmed, timed direct trips."""
from collections import defaultdict
from statistics import median
import sqlite3

from .trip_fuel import TANKS, parse_usage
from .mission_lifecycle import ledger_for, private_mode

MIN_TRIPS = 3
WINDOW = 9


def valid_duration(seconds):
    return type(seconds) is int and 0 < seconds <= 86400


def endpoint(value):
    return isinstance(value, str) and value.isprintable() and 0 < len(value) <= 200 and value == value.strip()


def samples(history, ship, tank=None):
    # MissionLedger returns newest first. Old records have no direct_trip.
    groups = defaultdict(list)
    seen = set()
    for record in history:
        trip = record.get('direct_trip')
        seconds = record.get('duration_seconds')
        token = record.get('id')
        if (not isinstance(trip, (list, tuple)) or len(trip) != 2
                or not all(endpoint(n) for n in trip) or trip[0].casefold() == trip[1].casefold()
                or not ship or str(record.get('ship')).casefold() != ship.casefold()
                or not isinstance(token, str) or not token or token in seen
                or record.get('outcome') != 'Record closed' or record.get('result') == 'Failed'
                or not record.get('departed') or not record.get('arrived') or not valid_duration(seconds)):
            continue
        seen.add(token)
        value = seconds
        if tank is not None:
            fuel = record.get('trip_fuel')
            value = fuel.get(tank) if isinstance(fuel, dict) else None
            if type(value) is not int or not 0 <= value <= 100:
                continue
        values = groups[tuple(trip)]
        if len(values) < WINDOW:
            values.append(value)
    return groups


def learned(history, ship):
    result = {}
    for tank in TANKS:
        for leg, values in samples(history, ship, tank).items():
            result.setdefault(leg, {})[tank] = (median(values) if len(values) >= MIN_TRIPS else None, len(values))
    return result


def adapt(edges, sources, groups):
    legs = {(a,b):minutes for a,b,minutes in edges}
    labels = dict(sources)
    for key, values in groups.items():
        if len(values) < MIN_TRIPS:
            continue
        if key in legs and not labels.get(key, '').startswith('estimated'):
            continue
        legs[key] = round(median(values)/60, 2)
        labels[key] = f'learned median · {len(values)} direct trips'
    return [(a,b,t) for (a,b),t in legs.items()], labels


def locations(kb, groups):
    names = {n for pair in groups for n in pair}
    if kb is not None:
        with kb.connect() as db:
            for (title,) in db.execute("SELECT name FROM records WHERE records MATCH ? AND category='locations' "
                                       "GROUP BY name COLLATE NOCASE HAVING count(*)=1 LIMIT 20000",
                                       ('category : "locations"',)):
                if endpoint(title):
                    names.add(title)
    return sorted(names, key=str.casefold)


def open_trips(parent):
    from PySide6.QtCore import QStringListModel, Qt
    from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel,
                                   QMessageBox, QPlainTextEdit, QLineEdit)
    from .wheel_guard import PageComboBox
    owner = parent.owner
    title = 'Direct trips'
    if private_mode(owner):
        QMessageBox.information(parent, title, 'Unavailable in private mode.')
        return
    ship = owner.hud_history.ship
    if not ship:
        QMessageBox.information(parent, title, 'Select a named ship first.')
        return
    ledger = ledger_for(owner)
    mission = ledger.active
    editable = bool(mission and mission.ship == ship and not mission.private
                    and mission.phase == 'Postflight' and valid_duration(mission.duration_seconds))
    try:
        history = ledger.records(ship)
        groups = samples(history, ship)
        fuel = learned(history, ship)
        names = locations(getattr(owner, 'kb', None), groups) if editable else []
    except (OSError, sqlite3.Error) as exc:
        QMessageBox.warning(parent, title, str(exc))
        return
    dialog = QDialog(parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle(title + ' · ' + ship)
    form = QFormLayout(dialog)
    note = QLabel('After reporting arrival, tag only uninterrupted trips without mission work. '
                  'Close the mission to save. Failed and abandoned missions are ignored. '
                  'Shopping routes use the median of 3–9 recent trips unless a saved time takes priority.')
    note.setWordWrap(True)
    form.addRow(note)
    if editable:
        form.addRow(QLabel(f'Departure to arrival · {mission.duration_seconds/60:.2f} min'))
        model = QStringListModel([''] + names, dialog)
        boxes = []
        for label, value in zip(('From','To'), mission.direct_trip or ('','')):
            box = PageComboBox()
            box.setModel(model)
            box.setEditable(True)
            box.setInsertPolicy(PageComboBox.InsertPolicy.NoInsert)
            box.setCurrentText(value)
            form.addRow(label, box)
            boxes.append(box)
        form.addRow(QLabel('Use exact location names. Clear both fields to remove this tag.'))
        form.addRow(QLabel('Optional fuel used · 80% to 65% means 15. Leave blank if refueled or unknown.'))
        readings = {}
        for tank in TANKS:
            field = QLineEdit()
            field.setAccessibleName(tank + ' used')
            field.setText(str((mission.trip_fuel or {}).get(tank, '')))
            form.addRow(tank + ' used (%)', field)
            readings[tank] = field
    output = QPlainTextEdit()
    output.setReadOnly(True)
    lines = []
    for (a,b), values in sorted(groups.items()):
        status = f'{median(values)/60:.2f} min median' if len(values) >= MIN_TRIPS else f'{MIN_TRIPS-len(values)} more needed'
        lines.append(f'{a} → {b} · {len(values)} trips · {status}')
        for tank, (usage, count) in fuel.get((a,b), {}).items():
            trend = f'{usage:g}% median' if usage is not None else f'{MIN_TRIPS-count} more needed'
            lines.append(f'  {tank} · {count} readings · {trend}')
    output.setPlainText('\n'.join(lines) or 'No completed direct trips yet.')
    form.addRow(output)

    def commit():
        if (private_mode(owner) or ledger.active is not mission or mission.private
                or owner.hud_history.ship != ship or mission.phase != 'Postflight'):
            dialog.reject()
            return
        a,b = (box.currentText().strip() for box in boxes)
        if (a or b) and (not endpoint(a) or not endpoint(b) or a.casefold() == b.casefold()):
            QMessageBox.warning(dialog, title, 'Select two different locations, up to 200 characters each.')
            return
        try:
            usage = {tank: value for tank, field in readings.items()
                     if (value := parse_usage(field.text())) is not None}
        except ValueError as exc:
            QMessageBox.warning(dialog, title, str(exc))
            return
        mission.direct_trip = (a,b) if a else None
        mission.trip_fuel = usage if a else None
        dialog.accept()

    button = QDialogButtonBox.StandardButton
    buttons = QDialogButtonBox(button.Save | button.Cancel if editable else button.Close)
    if editable:
        buttons.accepted.connect(commit)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    dialog.resize(560, 420)
    dialog.exec()
