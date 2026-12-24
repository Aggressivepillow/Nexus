"""The Loadout page: pick a ship, pick a part for each hardpoint, watch the figures change (logic in loadout_board.py)."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QCompleter, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSplitter, QVBoxLayout, QWidget

from . import loadout_board as board
from .core import DATA
from .mission_lifecycle import private_mode
from .ready_records import stamp
from .settings_qt import card_page
from .wheel_guard import PageComboBox

NARROW = 900       # below this the figures go under the hardpoints


def words(text, name='cardNote', ink=''):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setObjectName(name)
    if ink:
        label.setProperty('ink', ink)
    return label


def plain():
    widget = QWidget()
    widget.setObjectName('cardBody')       # no fill of its own inside a card
    return widget


class LoadoutPage(QWidget):
    def __init__(self, owner, folder=None):
        super().__init__()
        self.owner, self.folder = owner, folder or DATA
        self.ships, self.parts, self.seen, self.ship, self.saved = {}, None, None, None, None
        self.combos = {}
        column = QVBoxLayout(self)
        column.setContentsMargins(14, 10, 6, 0)
        top = QHBoxLayout()
        column.addLayout(top)
        self.pick = PageComboBox()
        self.pick.setEditable(True)
        self.pick.setInsertPolicy(self.pick.InsertPolicy.NoInsert)
        self.pick.setAccessibleName('Ship')
        self.pick.setMinimumContentsLength(24)
        self.pick.lineEdit().setPlaceholderText('Type a ship name')
        self.pick.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.pick.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.pick.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        top.addWidget(QLabel('Ship'))
        self.pick.setMaximumWidth(560)
        top.addWidget(self.pick, 1)
        self.reset = QPushButton('Back to factory loadout')
        self.reset.clicked.connect(self.factory)
        top.addWidget(self.reset)
        top.addStretch(1)
        self.about = words('', 'quiet')
        column.addWidget(self.about)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(10)
        column.addWidget(self.split, 1)
        self.left, self.right = QScrollArea(), QScrollArea()
        for area in (self.left, self.right):
            area.setWidgetResizable(True)
            self.split.addWidget(area)
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(1, 2)
        self.pick.activated.connect(lambda _: self.choose(self.pick.currentText()))
        self.pick.lineEdit().returnPressed.connect(lambda: self.choose(self.pick.currentText()))

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.refresh)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        way = Qt.Orientation.Vertical if self.width() < NARROW else Qt.Orientation.Horizontal
        if self.split.orientation() != way:
            self.split.setOrientation(way)

    # ---- data ----

    def refresh(self):
        """Read the ships again when the saved records changed (a download or a stats file)."""
        with self.owner.kb.connect() as db:
            now = stamp(db)
        if now == self.seen and now is not None:
            return
        self.seen = now
        self.ships, self.parts = board.fleet(self.owner.kb), board.Parts(self.owner.kb)
        if self.saved is None:
            self.saved = board.read(self.folder)
        name = self.ship['name'] if self.ship else self.saved['last']
        self.pick.blockSignals(True)
        self.pick.clear()
        self.pick.addItems(list(self.ships))
        self.pick.blockSignals(False)
        self.pick.setEnabled(bool(self.ships))
        self.ship = None
        self.choose(name if name in self.ships else next(iter(self.ships), ''))

    def choose(self, name):
        found = self.ships.get(name) or next((row for key, row in self.ships.items() if key.casefold() == name.strip().casefold()), None)
        if found is None:
            if not self.ships:
                self.about.setText('No ship records yet. Go to Knowledge and press Update all knowledge.')
                self.reset.setEnabled(False)
            elif self.ship:
                self.pick.setCurrentText(self.ship['name'])
            return
        self.ship = found
        self.pick.setCurrentText(found['name'])
        self.remember(last=found['name'])
        self.left.verticalScrollBar().setValue(0)
        self.right.verticalScrollBar().setValue(0)
        self.draw()

    def chosen(self):
        return self.saved['ships'].get(self.ship['name'], {})

    def remember(self, *, last=None, picks=None):
        """Keep the choice; written to disk unless private mode is on."""
        if last is not None:
            self.saved['last'] = last
        if picks is not None:
            if picks:
                self.saved['ships'][self.ship['name']] = picks
            else:
                self.saved['ships'].pop(self.ship['name'], None)
        if private_mode(self.owner):
            return
        try:
            board.write(self.folder, self.saved)
        except (OSError, ValueError):
            self.about.setText('Your loadout could not be saved on this PC. It stays until Nexus closes.')

    def factory(self):
        if self.ship:
            self.remember(picks={})
            self.draw()

    def fit(self, path, ident, factory):
        picks = dict(self.chosen())
        # A different mount or rack has its own ports: forget what was picked inside the old one.
        picks = {k: v for k, v in picks.items() if not k.startswith(path + '/')}
        if ident == factory:
            picks.pop(path, None)
        else:
            picks[path] = ident
        self.remember(picks=picks)
        QTimer.singleShot(0, self.draw)       # not while the box that asked is still busy

    # ---- drawing ----

    def draw(self):
        ship = self.ship
        stock = board.slots(self.parts, ship)
        fitted = board.slots(self.parts, ship, self.chosen())
        self.about.setText(board.note(ship, fitted) + ('  Private mode: changes are not saved.' if private_mode(self.owner) else ''))
        self.reset.setEnabled(any(s['changed'] for s in fitted))
        self.draw_slots(ship, fitted)
        self.draw_sheet(board.sheet(ship, stock, fitted), board.shopping(fitted))

    def page(self, area):
        holder = QWidget()
        cards = card_page(holder)
        holder.layout().setContentsMargins(0, 0, 8, 12)
        return holder, cards

    def show_page(self, area, holder):
        at = area.verticalScrollBar().value()
        area.setWidget(holder)
        area.verticalScrollBar().setValue(at)

    def draw_slots(self, ship, fitted):
        holder, cards = self.page(self.left)
        self.combos, group, offered = {}, None, {}
        for slot in fitted:
            if slot['group'] != group:
                group = slot['group']
                cards.addRow(words(group, 'sectionHeading'))
            box = plain()
            lines = QVBoxLayout(box)
            lines.setContentsMargins(slot['depth'] * 18, 0, 0, 0)
            lines.setSpacing(3)
            port = slot['port']
            title = slot['label'] + (f" · size {size_text(port)}" if size_text(port) else '')
            lines.addWidget(words(title, 'cardNote'))
            options = []
            if slot['editable']:
                key = repr((port.get('compatible_types'), port.get('sizes'), port.get('port_tags'), port.get('required_tags')))
                if key not in offered:
                    offered[key] = board.choices(self.parts, port, ship)
                options = offered[key]
            if options:
                lines.addWidget(self.combo(ship, slot, options))
            else:
                fixed = slot['name'] or 'Empty'
                lines.addWidget(words(fixed + ('' if slot['editable'] else ' (fixed)'), 'cardNote'))
            shown = board.part_line(slot['part'])
            detail = ' · '.join(filter(None, (shown if ' · ' in shown else '', self.old(ship, slot['part']))))
            if detail:
                lines.addWidget(words(detail, 'quiet'))
            elif slot['id'] and slot['part'] is None and slot['editable']:
                lines.addWidget(words('No record of this part, so its figures are not counted.', 'quiet'))
            price = board.price_line(slot['part'])
            if price and slot['changed']:
                lines.addWidget(words(price, 'quiet'))
            cards.addRow(box)
        if not fitted:
            cards.addRow(words('The records list no hardpoints for this ship.'))
        self.show_page(self.left, holder)

    def combo(self, ship, slot, options):
        box = PageComboBox()
        box.setAccessibleName(slot['label'])
        box.setMinimumContentsLength(16)
        box.setSizeAdjustPolicy(box.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        box.addItem('Empty', '')
        ids = {row['uuid'] for row in options}
        if slot['id'] and slot['id'] not in ids:
            box.addItem((slot['name'] or 'Factory part') + ('  (factory)' if not slot['changed'] else ''), slot['id'])
        if slot['factory'] and slot['factory'] not in ids and slot['factory'] != slot['id']:
            box.addItem((slot['factory_name'] or 'Factory part') + '  (factory)', slot['factory'])
        for row in options:
            marks = ('  (factory)' if row['uuid'] == slot['factory'] else '') + (f'  ({board.data_version(row)} figures)' if self.old(ship, row) else '')
            box.addItem(f"{row['name']}  —  {board.part_line(row)}{marks}", row['uuid'])
        box.setCurrentIndex(max(0, box.findData(slot['id'])))
        box.activated.connect(lambda i, path=slot['path'], factory=slot['factory'], box=box: self.fit(path, box.itemData(i), factory))
        self.combos[slot['path']] = box
        return box

    def old(self, ship, part):
        """A line for a part whose newest figures are older than the ship's."""
        if not part or board.patch(part.get('version'))[:3] >= board.patch(ship.get('version'))[:3]:
            return ''
        return f'Older figures ({board.data_version(part) or "unknown version"})'

    def draw_shopping(self, cards, found):
        """Where to buy what was changed; no card while the loadout is the factory one."""
        lines = board.shopping_lines(found)
        if not lines:
            return
        cards.addRow(words('Shopping list', 'sectionHeading'))
        for shop, line in lines:
            cards.addRow(words(shop or line, 'cardNote' if shop else 'quiet'))
        if found['source']:
            cards.addRow(words(found['source'], 'quiet'))
        text = '\n'.join([f"Shopping list for the {self.ship['name']}"] + [shop or '  ' + line for shop, line in lines])
        button = QPushButton('Copy list')
        button.clicked.connect(lambda _=False, text=text: QApplication.clipboard().setText(text))
        cards.addRow(button)

    def draw_sheet(self, sheet, found):
        holder, cards = self.page(self.right)
        self.draw_shopping(cards, found)
        for title, lines in sheet:
            cards.addRow(words(title, 'sectionHeading'))
            for line in lines:
                value = line['value'] + (f"  (was {line['was']})" if line['was'] else '')
                box = plain()
                column = QVBoxLayout(box)
                column.setContentsMargins(0, 0, 0, 0)
                column.setSpacing(1)
                row = QHBoxLayout()
                column.addLayout(row)
                name = words(line['name'], 'quiet')
                row.addWidget(name, 1)
                shown = words(value, '', {True: 'accent', False: 'caution'}.get(line['good'], ''))
                shown.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                shown.setAccessibleName(line['name'])
                row.addWidget(shown, 1)
                if line['note']:
                    column.addWidget(words(line['note'], 'quiet'))
                cards.addRow(box)
        cards.addRow(words(board.FACTORY_ONLY, 'quiet'))
        self.show_page(self.right, holder)


def size_text(port):
    sizes = port.get('sizes') or {}
    low, high = sizes.get('min'), sizes.get('max')
    if not isinstance(low, (int, float)) or not isinstance(high, (int, float)) or not high:
        return ''
    return f'{low:g}' if low == high else f'{low:g} to {high:g}'
