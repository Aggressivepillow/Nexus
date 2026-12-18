"""Read-only contract comparisons using manual estimates and local history."""
from fractions import Fraction

from .mission_analytics import money, parse_amount, percentage
from .mission_recommendations import MIN_SAMPLE, evidence, store_for
from .mission_lifecycle import ledger_for, private_mode


def estimate(reward, expenses, minutes, risk, loss):
    reward, expenses, loss = (parse_amount(value) for value in (reward, expenses, loss))
    if None in (reward, expenses, loss):
        raise ValueError('Enter all amounts. Use 0 for no expense or loss.')
    minutes, risk = parse_amount(minutes), parse_amount(risk)
    if not minutes:
        raise ValueError('Enter a positive duration in whole minutes.')
    if risk is None or risk > 100:
        raise ValueError('Enter a failure chance from 0 to 100%.')
    success = reward - expenses
    failure = -expenses - loss
    expected = Fraction(success * (100 - risk) + failure * risk, 100)
    return success, failure, expected, expected * 60 / minutes


def compare(offers, records):
    lines, rates = [], []
    for name, (kind, *values) in zip(('A', 'B'), offers, strict=True):
        try:
            success, failure, expected, hourly = estimate(*values)
        except ValueError as exc:
            raise ValueError(f'Offer {name} · {exc}') from exc
        rates.append(hourly)
        past = evidence(records, kind)
        lines.extend([
            f'{name} · {kind} · Net on success {money(success)} · Net on failure {money(failure)}',
            f'Expected net {money(round(expected))} · {money(round(hourly))}/h',
        ])
        timed, known = past['timed'], past['known']
        rate = money(past['net_hour']) + '/h' if timed >= MIN_SAMPLE else 'too few timed records'
        wins = percentage(past['success_rate']) if known >= MIN_SAMPLE else 'too few outcomes'
        lines.append(f'Ship history · {rate} ({timed} timed) · Success {wins} ({known} outcomes)')
    a, b = rates
    if max(rates) <= 0:
        summary = 'Neither offer has a positive expected return.'
    elif a == b:
        summary = 'Both offers have the same expected hourly return.'
    else:
        summary = f'Offer {"A" if a > b else "B"} has the higher expected net per hour.'
    return '\n'.join([summary, *lines])


def open_comparison(parent):
    from PySide6.QtWidgets import (QComboBox, QDialog, QGridLayout, QLabel, QLineEdit,
                                   QMessageBox, QPlainTextEdit, QPushButton)
    owner = parent.owner
    title = 'Compare contracts'
    if private_mode(owner):
        QMessageBox.information(parent, title, 'Unavailable in private mode.')
        return
    ship = owner.hud_history.ship
    if not ship:
        QMessageBox.information(parent, title, 'Select a named HUD ship first.')
        return
    ledger = ledger_for(owner)
    try:
        kinds = store_for(ledger).load(ship).supported
    except (OSError, ValueError) as exc:
        QMessageBox.warning(parent, title, str(exc))
        return
    if not kinds:
        QMessageBox.information(parent, title, 'Confirm supported professions in Mission preferences first.')
        return
    dialog = QDialog(parent)
    dialog.setWindowTitle(title + ' · ' + ship)
    grid = QGridLayout(dialog)
    note = QLabel('Manual estimates in whole aUEC. Expenses and duration apply either way. '
                  'Failure pays no reward and adds any extra loss. History is for reference only. '
                  'Comparing does not save or accept a contract.')
    note.setWordWrap(True)
    grid.addWidget(note, 0, 0, 1, 3)
    result = QPlainTextEdit()
    result.setReadOnly(True)
    result.setPlaceholderText('Enter both offers and compare. Results round to the nearest aUEC.')
    labels = ('Profession', 'Reward on success', 'Expenses', 'Total minutes',
              'Failure chance (%)', 'Extra loss on failure')
    for row, label in enumerate(labels, 2):
        grid.addWidget(QLabel(label), row, 0)
    columns = []
    for col, name in enumerate(('Offer A', 'Offer B'), 1):
        grid.addWidget(QLabel(name), 1, col)
        kind = QComboBox()
        kind.addItems(kinds)
        kind.currentIndexChanged.connect(result.clear)
        grid.addWidget(kind, 2, col)
        fields = []
        for row, label in enumerate(labels[1:], 3):
            field = QLineEdit()
            field.setAccessibleName(name + ' ' + label)
            field.textChanged.connect(result.clear)
            grid.addWidget(field, row, col)
            fields.append(field)
        columns.append((kind, fields))

    def evaluate():
        if private_mode(owner) or owner.hud_history.ship != ship:
            dialog.reject()
            return
        offers = [(kind.currentText(), *(f.text() for f in fields)) for kind, fields in columns]
        try:
            result.setPlainText(compare(offers, ledger.records(ship)))
        except (ValueError, OSError) as exc:
            result.setPlainText(str(exc))

    button = QPushButton('Compare expected returns')
    button.clicked.connect(evaluate)
    grid.addWidget(button, 8, 0, 1, 3)
    grid.addWidget(result, 9, 0, 1, 3)
    dialog.resize(720, 540)
    dialog.exec()
