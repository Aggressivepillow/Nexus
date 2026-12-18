"""Read-only round trips over player-recorded directed travel legs."""
from collections import defaultdict
from decimal import Decimal
from heapq import heappop, heappush
from itertools import count
import sqlite3

from .mission_gear import alternatives, analyze, entries, CHECKS, PARTS
from .mission_lifecycle import ledger_for, private_mode
from .installed_loadout import load
from .mission_recommendations import store_for
from .mission_analytics import parse_amount
from .gameplay import numeric


def travel_legs(kb):
    with kb.connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='plan_legs'").fetchone():
            return []
        edges = db.execute('SELECT origin,destination,minutes FROM plan_legs LIMIT 2001').fetchall()
    if len(edges) > 2000 or any(not numeric(t) or not 0 < t <= 1440 for _, _, t in edges):
        raise ValueError('Review saved travel legs before planning.')
    return edges


def offers_for(kb, ship, row, parts):
    offers = {}
    for part in parts:
        for item in alternatives(kb, ship, PARTS[part], entries(row), limit=None):
            for ident, terminal, price, stamp in item.quotes:
                key = (terminal, ident)
                offer = (price, f'{item.description} · {terminal} #{ident} · {stamp.date()}')
                by_part = offers.setdefault(key, {})
                if part not in by_part or offer < by_part[part]:
                    by_part[part] = offer
    return offers


def route(edges, origin, offers, locations, parts, rate, cheapest=False, sources=None):
    # Each state tracks location and purchased types. Nonnegative costs allow
    # the first completed round trip popped from the heap to settle the result.
    if not parts or len(parts) > 5:
        raise ValueError('Select one to five part types.')
    if type(rate) is not int or rate < 0:
        raise ValueError('Enter travel cost per minute in whole aUEC.')
    graph = defaultdict(list)
    for a, b, duration in edges:
        graph[a].append((b, Decimal(str(duration))))
    shops = defaultdict(dict)
    bits = {part: 1 << i for i, part in enumerate(sorted(parts))}
    for terminal, node in locations.items():
        if not node:
            continue
        for part, offer in offers[terminal].items():
            if part in bits and (part not in shops[node] or offer < shops[node][part]):
                shops[node][part] = offer
    missing = set(parts) - {p for shop in shops.values() for p in shop}
    if missing:
        return 'No mapped purchase quote for ' + ', '.join(sorted(missing)) + '.'
    queue, best, previous = [], {}, {}
    serial = count()

    def push(state, minutes, stops, goods, parent, action):
        total = goods + minutes * rate
        score = (total, minutes, stops) if cheapest else (minutes, stops, total)
        if state not in best or score < best[state]:
            best[state] = score
            previous[state] = (parent, action)
            heappush(queue, (score, next(serial), state, minutes, stops, goods))

    push((origin, 0), Decimal(0), 0, Decimal(0), None, 'Start at ' + origin)
    while queue:
        score, _, state, minutes, stops, goods = heappop(queue)
        if best[state] != score:
            continue
        node, mask = state
        if node == origin and mask == (1 << len(bits)) - 1:
            steps = []
            while state is not None:
                state, action = previous[state]
                steps.append(action)
            travel = minutes * rate
            return '\n'.join([f'Round trip · {minutes:,f} min · {stops} shopping stop{"s" if stops != 1 else ""}',
                              f'Parts {goods:,.2f} + travel {travel:,.2f} = {goods+travel:,.2f} aUEC',
                              *reversed(steps), 'One per selected type. Verify fit, prices and stock in game.'])
        for dest, duration in graph[node]:
            source = (sources or {}).get((node,dest), 'saved time')
            push((dest, mask), minutes+duration, stops, goods, state, f'Fly to {dest} · {duration:f} min · {source}')
        shop = shops.get(node, {})
        subset = available = sum(bits[p] for p in shop) & ~mask
        while subset:
            selected = [shop[p] for p in shop if bits[p] & subset]
            action = '\n'.join(f'Buy {detail} · {price:,.2f} aUEC' for price, detail in selected)
            push((node, mask | subset), minutes, stops+1, goods+sum(p for p, _ in selected), state, action)
            subset = (subset-1) & available
    return 'No complete round trip using mapped terminals and saved directed legs. Check return legs.'


def open_route(parent):
    from PySide6.QtCore import QStringListModel
    from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QLabel, QLineEdit,
                                   QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
                                   QVBoxLayout, QWidget)
    from .wheel_guard import PageComboBox
    owner = parent.owner
    title = 'Shopping route'
    if private_mode(owner):
        QMessageBox.information(parent, title, 'Unavailable in private mode.')
        return
    ship = owner.hud_history.ship
    kb = getattr(owner, 'kb', None)
    if not ship or kb is None:
        QMessageBox.information(parent, title, 'Select a named ship with a local catalog.')
        return
    ledger = ledger_for(owner)
    try:
        row, gaps = load(ledger, ship)
        roles = store_for(ledger).load(ship).supported
        reported = {gaps[r] for r in roles if r in gaps}
        possible = {CHECKS[r][0] for r in analyze(kb, roles, row, gaps)}
        parts = sorted(reported | possible)
        if not parts:
            raise ValueError('No equipment gaps for supported professions. Check Mission preferences and Installed loadout.')
        from .travel_estimates import network
        edges, sources = network(kb, ship, travel_legs(kb))
        from .trip_learning import adapt, samples
        try:
            edges, sources = adapt(edges, sources, samples(ledger.records(ship), ship))
        except OSError:
            pass  # Saved and stock travel times remain usable during a history outage.
        if not edges:
            raise ValueError('No usable routes. Save each direction using /leg-set origin | destination | minutes or /leg-set origin | destination | km | scm or quantum.')
        offers = offers_for(kb, ship, row, parts)
        if not offers:
            raise ValueError('No compatible parts with matching local purchase quotes from the last 30 days.')
    except (OSError, ValueError, sqlite3.Error) as exc:
        QMessageBox.information(parent, title, str(exc))
        return
    dialog = QDialog(parent)
    dialog.setWindowTitle(title + ' · ' + ship)
    layout = QVBoxLayout(dialog)
    note = QLabel('Select one unit per type. Match terminals to saved locations. Blank locations are skipped. '
                  'Quotes cover the last 30 days. Travel time excludes shopping time.')
    if any(source.startswith('estimated') for source in sources.values()):
        note.setText(note.text() + ' Stock speed estimates omit acceleration, spooling and landing. Verify fuel and access.')
    note.setWordWrap(True)
    layout.addWidget(note)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    panel = QWidget()
    scroll.setWidget(panel)
    layout.addWidget(scroll, 2)
    form = QFormLayout(panel)
    output = QPlainTextEdit()
    output.setReadOnly(True)
    nodes = sorted({v for a,b,_ in edges for v in (a,b)})
    model = QStringListModel([''] + nodes, dialog)

    def selector(value):
        box = PageComboBox()
        box.setModel(model)
        box.setCurrentIndex(box.findText(value) if value in nodes else 0)
        box.currentIndexChanged.connect(output.clear)
        return box

    origin = selector('')
    form.addRow('Start and return', origin)
    rate = QLineEdit()
    rate.setPlaceholderText('Whole aUEC per flight minute')
    rate.textChanged.connect(output.clear)
    form.addRow('Travel cost per minute', rate)
    cheapest = QCheckBox('Minimize total cost instead of flight time')
    cheapest.toggled.connect(output.clear)
    form.addRow(cheapest)
    checks = {}
    for part in parts:
        quoted = any(part in values for values in offers.values())
        status = 'Reported' if part in reported else 'Possible'
        check = QCheckBox(f'{part} · {status}' + ('' if quoted else ' · no quote'))
        check.setEnabled(quoted)
        check.setChecked(quoted and part in reported)
        check.toggled.connect(output.clear)
        form.addRow(check)
        checks[part] = check
    mapping = {}
    from PySide6.QtCore import Qt
    for key in sorted(offers):
        label = QLabel(f'{key[0]} #{key[1]}')
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        mapping[key] = selector(key[0])
        form.addRow(label, mapping[key])

    def plan():
        if private_mode(owner) or owner.hud_history.ship != ship:
            dialog.reject()
            return
        if not origin.currentText():
            output.setPlainText('Choose a starting location.')
            return
        try:
            result = route(edges, origin.currentText(), offers,
                           {k: box.currentText() for k, box in mapping.items()},
                           {p for p, box in checks.items() if box.isChecked()},
                           parse_amount(rate.text()), cheapest.isChecked(), sources)
        except ValueError as exc:
            result = str(exc)
        output.setPlainText(result)

    button = QPushButton('Plan round trip')
    button.clicked.connect(plan)
    layout.addWidget(button)
    layout.addWidget(output, 1)
    dialog.resize(740, 650)
    dialog.exec()
