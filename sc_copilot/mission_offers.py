"""Read-only contract comparisons using manual estimates and local history."""
from fractions import Fraction

from .trip_learning import learned
from .trip_fuel import TANKS, round_trips, forecast
from .mission_analytics import money, parse_amount, percentage
from .mission_recommendations import MIN_SAMPLE, evidence, store_for
from .mission_lifecycle import ledger_for, private_mode


def estimate(reward, expenses, minutes, risk, loss, travel=0, fuel_cost=0):
    reward, expenses, loss = (parse_amount(value) for value in (reward, expenses, loss))
    if None in (reward, expenses, loss):
        raise ValueError('Enter all amounts. Use 0 for no expense or loss.')
    minutes, risk = parse_amount(minutes), parse_amount(risk)
    if minutes is not None:
        minutes += travel
    if not minutes:
        raise ValueError('Enter a positive duration in whole minutes.')
    if risk is None or risk > 100:
        raise ValueError('Enter a failure chance from 0 to 100%.')
    expenses += fuel_cost
    success = reward - expenses
    failure = -expenses - loss
    expected = Fraction(success * (100 - risk) + failure * risk, 100)
    return success, failure, expected, expected * 60 / minutes


def quantity(value, label, maximum=10**12):
    value = value.strip()
    if not (value.isascii() and value.isdecimal() and len(value) <= 13 and int(value) <= maximum):
        raise ValueError(f'Enter {label} as a whole number from 0 to {maximum:,}.')
    return int(value)


def compare(offers, records, available, plans=None, settings=None):
    plans = plans or {}
    fuel = None if all(name in plans for name in ('A','B')) else quantity(available[0], 'available fuel (%)', 100)
    space = quantity(available[1], 'free cargo space (SCU)')
    lines, rates = [], {}
    for name, (kind, values, equipment) in zip(('A', 'B'), offers, strict=True):
        try:
            reward, expenses, work, risk, loss, travel, cost, burn, cargo = values
            travel = quantity(travel, 'travel minutes')
            issues = []
            if name in plans:
                cost, issues, detail = forecast(plans[name], settings)
                lines.append(f'{name} · Learned round trip · {detail}')
            else:
                cost = quantity(cost, 'fuel cost')
                burn = quantity(burn, 'required fuel (%)', 100)
                if burn > fuel:
                    issues.append(f'fuel short by {burn - fuel} percentage points')
            cargo = quantity(cargo, 'required cargo space (SCU)')
            work = quantity(work, 'work minutes')
            success, failure, expected, hourly = estimate(
                reward, expenses, str(work), risk, loss, travel, cost)
        except ValueError as exc:
            raise ValueError(f'Offer {name} · {exc}') from exc
        if cargo > space:
            issues.append(f'cargo space short by {cargo - space} SCU')
        if equipment != 'Ready or unnecessary':
            issues.append('equipment missing' if equipment == 'Missing' else 'equipment unconfirmed')
        if not issues:
            rates[name] = hourly
        status = ', '.join(issues) if issues else 'requirements met'
        lines.append(f'{name} · {status} · {work + travel} min including travel · fuel cost {money(cost)}')
        past = evidence(records, kind)
        lines.extend([
            f'{name} · {kind} · Net on success {money(success)} · Net on failure {money(failure)}',
            f'Expected net {money(round(expected))} · {money(round(hourly))}/h',
        ])
        timed, known = past['timed'], past['known']
        rate = money(past['net_hour']) + '/h' if timed >= MIN_SAMPLE else 'too few timed records'
        wins = percentage(past['success_rate']) if known >= MIN_SAMPLE else 'too few outcomes'
        lines.append(f'Ship history · {rate} ({timed} timed) · Success {wins} ({known} outcomes)')
    if not rates:
        summary = 'No recommendation. Check both offers for unmet requirements.'
    elif max(rates.values()) <= 0:
        summary = 'No feasible offer has a positive expected return.'
    elif len(rates) == 2 and rates['A'] == rates['B']:
        summary = 'Both offers have the same expected hourly return.'
    else:
        winner = max(rates, key=rates.get)
        summary = f'Offer {winner} is the only feasible choice.' if len(rates) == 1 else (
            f'Offer {winner} has the higher expected net per hour.')
    return '\n'.join([summary, *lines])


def open_comparison(parent):
    from PySide6.QtWidgets import (QComboBox, QDialog, QGridLayout, QLabel, QLineEdit,
                                   QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)
    owner = parent.owner
    title = 'Compare contracts'
    if private_mode(owner):
        QMessageBox.information(parent, title, 'Unavailable in private mode.')
        return
    ship = owner.hud_history.ship
    if not ship:
        QMessageBox.information(parent, title, 'Select a named HUD ship first.')
        return
    from .installed_loadout import load, open_loadout
    ledger = ledger_for(owner)
    try:
        kinds = store_for(ledger).load(ship).supported
        row, gaps = load(ledger, ship)
        routes = round_trips(learned(ledger.records(ship), ship))
    except (OSError, ValueError) as exc:
        QMessageBox.warning(parent, title, str(exc))
        return
    if not kinds:
        QMessageBox.information(parent, title, 'Confirm supported professions in Mission preferences first.')
        return
    from .mission_gear import analyze
    hints = analyze(getattr(owner, 'kb', None), kinds, row, gaps)
    from .mission_specs import lookup
    from PySide6.QtCore import Qt
    stock = lookup(getattr(owner, 'kb', None), ship)
    dialog = QDialog(parent)
    dialog.setWindowTitle(title + ' · ' + ship)
    layout = QVBoxLayout(dialog)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    form = QWidget()
    scroll.setWidget(form)
    layout.addWidget(scroll, 2)
    grid = QGridLayout(form)
    note = QLabel(stock.summary + '\nUse whole numbers. Count round-trip travel and fuel separately from work and other '
                  'expenses. Include your reserve in fuel required, using the same tank for both offers. '
                  'Confirm all required equipment for each offer. Failure pays nothing and adds the extra '
                  'loss. Costs and time apply either way. Nothing is saved or accepted.')
    note.setTextFormat(Qt.TextFormat.PlainText)
    note.setWordWrap(True)
    grid.addWidget(note, 0, 0, 1, 3)
    gear = QPushButton('Review installed loadout')
    gear.setAutoDefault(False)
    gear.clicked.connect(lambda: open_loadout(dialog, owner, ship))
    grid.addWidget(gear, 1, 0)
    result = QPlainTextEdit()
    result.setReadOnly(True)
    result.setPlaceholderText('Enter both offers and compare. Results round to the nearest aUEC.')
    available = []
    for col, label in enumerate(('Fuel available (%)', 'Free cargo (SCU)'), 1):
        field = QLineEdit()
        field.setAccessibleName(label)
        field.textChanged.connect(result.clear)
        grid.addWidget(QLabel(label), 1, col)
        grid.addWidget(field, 2, col)
        available.append(field)
    if stock.cargo is not None:
        fill = QPushButton(f'Empty hold · use {stock.cargo} SCU')
        fill.setAutoDefault(False)
        fill.clicked.connect(lambda: available[1].setText(str(stock.cargo)))
        grid.addWidget(fill, 2, 0)
        available[1].setPlaceholderText(f'Stock capacity {stock.cargo} SCU')
    labels = ('Profession', 'Reward (aUEC)', 'Other expenses (aUEC)', 'Work minutes',
              'Failure chance (%)', 'Extra loss on failure (aUEC)', 'Travel minutes',
              'Fuel cost (aUEC)', 'Fuel required (%)', 'Cargo required (SCU)')
    grid.addWidget(QLabel('Required equipment'), 14, 0)
    for row, label in enumerate(labels, 4):
        grid.addWidget(QLabel(label), row, 0)
    columns = []
    for col, name in enumerate(('Offer A', 'Offer B'), 1):
        grid.addWidget(QLabel(name), 3, col)
        kind = QComboBox()
        kind.addItems(kinds)
        kind.currentIndexChanged.connect(result.clear)
        grid.addWidget(kind, 4, col)
        fields = []
        for row, label in enumerate(labels[1:], 5):
            field = QLineEdit()
            field.setAccessibleName(name + ' ' + label)
            field.textChanged.connect(result.clear)
            grid.addWidget(field, row, col)
            fields.append(field)
        equipment = QComboBox()
        equipment.setAccessibleName(name + ' equipment')
        equipment.addItems(('Unconfirmed', 'Ready or unnecessary', 'Missing'))
        equipment.currentIndexChanged.connect(result.clear)
        hint = QLabel()
        hint.setWordWrap(True)
        grid.addWidget(hint, 15, col)
        def reset_equipment(role, box=equipment, message=hint):
            message.setText('Reported missing · ' + gaps[role] if role in gaps else hints.get(role, ''))
            box.setCurrentText('Missing' if role in gaps else 'Unconfirmed')
            box.setToolTip('Reported missing · ' + gaps[role] if role in gaps else '')
        kind.currentTextChanged.connect(reset_equipment)
        reset_equipment(kind.currentText())
        grid.addWidget(equipment, 14, col)
        columns.append((kind, fields, equipment))

    selectors, tank_fields = {}, {}
    if routes:
        from .wheel_guard import PageComboBox
        guide = QLabel('Learned fuel replaces the two fuel fields for that offer. Enter each tank’s '
                       'current level, reserve and full refill price below. Include any work fuel in '
                       'your reserve and other expenses. Verify range before departure.')
        guide.setWordWrap(True)
        grid.addWidget(guide, 16, 0, 1, 3)
        grid.addWidget(QLabel('Round trip'), 17, 0)
        for col, (key, (_, fields, _)) in enumerate(zip(('A','B'), columns), 1):
            box = PageComboBox()
            box.addItem('Manual fuel')
            keys = sorted(routes)
            box.addItems([f'{a} ↔ {b}' for a,b in keys])
            def change(index, inputs=fields):
                for field in inputs[6:8]:
                    field.setEnabled(index == 0)
                available[0].setEnabled(any(not pick.currentIndex() for pick in selectors.values()))
                result.clear()
            selectors[key] = box
            box.currentIndexChanged.connect(change)
            grid.addWidget(box, 17, col)
        for i, label in enumerate(('Available (%)','Reserve (%)','Full tank (aUEC)'), 19):
            grid.addWidget(QLabel(label), i, 0)
        for col, tank in enumerate(TANKS, 1):
            grid.addWidget(QLabel(tank), 18, col)
            tank_fields[tank] = []
            for i in range(19,22):
                field = QLineEdit()
                field.textChanged.connect(result.clear)
                grid.addWidget(field, i, col)
                tank_fields[tank].append(field)

    def evaluate():
        if private_mode(owner) or owner.hud_history.ship != ship:
            dialog.reject()
            return
        offers = [(kind.currentText(), [f.text() for f in fields], equipment.currentText())
                  for kind, fields, equipment in columns]
        try:
            plans = {k: routes[keys[box.currentIndex()-1]] for k,box in selectors.items() if box.currentIndex()>0}
            settings = {}
            if plans:
                for tank,(current,reserve,price) in tank_fields.items():
                    settings[tank] = (quantity(current.text(), tank+' available', 100),
                                      quantity(reserve.text(), tank+' reserve', 100),
                                      quantity(price.text(), tank+' refill cost'))
            result.setPlainText(compare(offers, ledger.records(ship), [f.text() for f in available], plans, settings))
        except (ValueError, OSError) as exc:
            result.setPlainText(str(exc))

    button = QPushButton('Compare expected returns')
    button.clicked.connect(evaluate)
    layout.addWidget(button)
    layout.addWidget(result, 1)
    dialog.resize(800, 720)
    dialog.exec()
