"""The Outfit page: pick something for each place on the body, see it, what it adds up to and where to buy it (logic in outfit.py)."""
import threading

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QPushButton,
                               QScrollArea, QSplitter, QVBoxLayout, QWidget)

from . import outfit
from .core import DATA
from .item_value import money
from .mission_lifecycle import private_mode
from .ready_records import stamp
from .settings_qt import Switch
from .theme import COLORS
from .wheel_guard import PageComboBox

NARROW = 900                      # below this the details go under the pictures
CARD = QSize(132, 176)            # a picture in the gallery
SMALL = QSize(36, 48)             # beside a place in the outfit
BIG = QSize(228, 304)
WORKERS = 3
NAME = Qt.ItemDataRole.UserRole


class Pictures:
    """Downloads on a few background threads, newest wish first. The window collects what arrived with a timer."""
    def __init__(self, folder, fetch=outfit.fetch):
        self.folder, self.fetch = folder, fetch
        self.lock = threading.Lock()
        self.wanted, self.busy, self.failed, self.arrived, self.running = [], set(), set(), [], 0

    def want(self, url):
        with self.lock:
            if url in self.failed or url in self.busy:
                return
            if url in self.wanted:
                self.wanted.remove(url)
            self.wanted.append(url)
            del self.wanted[:-80]                     # scrolled far past: forget the oldest wishes
            if self.running >= WORKERS:
                return
            self.running += 1
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        while True:
            with self.lock:
                if not self.wanted:
                    self.running -= 1
                    return
                url = self.wanted.pop()
                self.busy.add(url)
            try:
                self.fetch(self.folder, url)
                ok = True
            except Exception:                         # a picture is never worth stopping for
                ok = False
            with self.lock:
                self.busy.discard(url)
                if ok:
                    self.arrived.append(url)
                else:
                    self.failed.add(url)

    def take(self):
        with self.lock:
            got, self.arrived = self.arrived, []
        return got

    def idle(self):
        with self.lock:
            return not (self.wanted or self.busy or self.arrived)

    def stop(self):
        with self.lock:
            self.wanted.clear()


def words(text='', name='cardNote'):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setObjectName(name)
    return label


def load(path, size):
    reader = QImageReader(str(path))
    reader.setDecideFormatFromContent(True)
    own = reader.size()
    if not own.isValid() or own.width() > 8000 or own.height() > 8000:
        return None
    reader.setScaledSize(own.scaled(size, Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    return None if image.isNull() else QPixmap.fromImage(image)


def blank(size, text):
    made = QPixmap(size)
    made.fill(QColor(COLORS['inset']))
    painter = QPainter(made)
    painter.setPen(QColor(COLORS['muted']))
    font = painter.font()
    font.setPixelSize(11 if size.width() > 60 else 9)
    painter.setFont(font)
    painter.drawText(made.rect().adjusted(3, 3, -3, -3), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)
    painter.end()
    return made


def as_icon(picture):
    """The same picture when its row is selected: Qt would tint it blue."""
    made = QIcon(picture)
    made.addPixmap(picture, QIcon.Mode.Selected)
    return made


class OutfitPage(QWidget):
    def __init__(self, owner, folder=None, fetch=outfit.fetch):
        super().__init__()
        self.owner, self.folder = owner, folder or DATA
        self.pictures = Pictures(self.folder, fetch)
        self.seen, self.data, self.slot = None, None, 'Core'
        self.rows, self.items, self.waiting = {}, {}, {}
        column = QVBoxLayout(self)
        column.setContentsMargins(14, 10, 8, 8)
        top = QHBoxLayout()
        column.addLayout(top)
        top.addWidget(QLabel('Saved outfits'))
        self.saved = PageComboBox()
        self.saved.setEditable(True)
        self.saved.setInsertPolicy(self.saved.InsertPolicy.NoInsert)
        self.saved.setAccessibleName('Saved outfit name')
        self.saved.lineEdit().setPlaceholderText('Name this outfit')
        self.saved.lineEdit().setMaxLength(60)
        self.saved.setMinimumContentsLength(16)
        self.saved.setMaximumWidth(360)
        top.addWidget(self.saved, 1)
        self.keep, self.drop, self.clear = QPushButton('Save'), QPushButton('Delete'), QPushButton('Take everything off')
        for button in (self.keep, self.drop):
            top.addWidget(button)
        top.addStretch(1)
        self.about = words('', 'quiet')
        column.addWidget(self.about)

        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(10)
        column.addWidget(self.split, 1)
        self.places = QListWidget()
        self.places.setAccessibleName('Places on the body')
        self.places.setIconSize(SMALL)
        self.places.setWordWrap(True)
        self.places.setMinimumWidth(170)
        self.places.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        for name, _ in outfit.SLOTS:
            item = QListWidgetItem(name)
            item.setData(NAME, name)
            self.places.addItem(item)
        self.split.addWidget(self.places)

        self.inner = QSplitter(Qt.Orientation.Horizontal)
        self.inner.setChildrenCollapsible(False)
        self.inner.setHandleWidth(10)
        self.split.addWidget(self.inner)
        middle = QWidget()
        lines = QVBoxLayout(middle)
        lines.setContentsMargins(0, 0, 0, 0)
        find = QHBoxLayout()
        lines.addLayout(find)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search by name')
        self.search.setClearButtonEnabled(True)
        self.search.setMaxLength(80)
        find.addWidget(self.search, 1)
        self.weight = PageComboBox()
        self.weight.setAccessibleName('Armor weight')
        self.weight.addItem('Any weight', '')
        for kind in outfit.WEIGHTS:
            self.weight.addItem(kind, kind)
        find.addWidget(self.weight)
        self.gallery = QListWidget()
        self.gallery.setAccessibleName('Things to wear')
        self.gallery.setViewMode(QListView.ViewMode.IconMode)
        self.gallery.setResizeMode(QListView.ResizeMode.Adjust)
        self.gallery.setMovement(QListView.Movement.Static)
        self.gallery.setUniformItemSizes(True)
        self.gallery.setWordWrap(True)
        self.gallery.setIconSize(CARD)
        self.gallery.setGridSize(QSize(CARD.width() + 18, CARD.height() + 64))
        self.gallery.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.gallery.setMinimumWidth(CARD.width() + 50)
        lines.addWidget(self.gallery, 1)
        foot = QHBoxLayout()
        lines.addLayout(foot)
        self.count = words('', 'quiet')
        foot.addWidget(self.count, 1)
        self.show_pictures = Switch('Show pictures')
        self.show_pictures.setMaximumWidth(190)
        foot.addWidget(self.show_pictures)
        self.inner.addWidget(middle)

        self.side = QScrollArea()
        self.side.setWidgetResizable(True)
        self.side.setMinimumWidth(270)
        self.side.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        holder.setObjectName('cardBody')
        holder.setMinimumWidth(1)             # always the panel's width, however wide the font makes a button
        side = QVBoxLayout(holder)
        self.piece_title = words('', 'sectionHeading')
        self.photo = QLabel()
        self.photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.photo.setAccessibleName('Picture of the piece')
        self.piece = words()
        self.off = QPushButton('Take this off')
        self.total_title = words('Whole outfit', 'sectionHeading')
        self.totals = words()
        self.buy_title = words('Where to buy it', 'sectionHeading')
        self.buy = words()
        for widget in (self.piece_title, self.photo, self.piece, self.off, self.total_title, self.totals, self.buy_title, self.buy, self.clear):
            side.addWidget(widget)
        side.addStretch(1)
        self.side.setWidget(holder)
        self.inner.addWidget(self.side)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.inner.setStretchFactor(0, 3)
        self.inner.setStretchFactor(1, 1)
        self.split.setSizes([240, 1000])
        self.inner.setSizes([700, 320])

        self.timer = QTimer(self)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.collect)
        self.places.currentItemChanged.connect(lambda item, _: item and self.open_slot(item.data(NAME)))
        self.gallery.itemClicked.connect(lambda item: self.wear(item.data(NAME)))
        self.gallery.itemActivated.connect(lambda item: self.wear(item.data(NAME)))
        self.gallery.verticalScrollBar().valueChanged.connect(lambda _: self.look())
        self.search.textChanged.connect(lambda _: self.fill())
        self.weight.currentIndexChanged.connect(lambda _: self.fill())
        self.off.clicked.connect(lambda: self.wear(None))
        self.clear.clicked.connect(self.strip)
        self.keep.clicked.connect(self.save_outfit)
        self.drop.clicked.connect(self.delete_outfit)
        self.saved.activated.connect(lambda _: self.open_outfit(self.saved.currentText()))
        self.show_pictures.toggled.connect(self.pictures_switched)

    def minimumSizeHint(self):
        # Narrow windows put the details under the pictures; the hint must not stop the window getting that narrow.
        return QSize(520, 240)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.refresh)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        way = Qt.Orientation.Vertical if self.width() < NARROW else Qt.Orientation.Horizontal
        if self.inner.orientation() != way:
            self.inner.setOrientation(way)
        QTimer.singleShot(0, self.look)

    # ---- data ----

    def refresh(self):
        """Read the records again when they changed (a download or a stats file)."""
        with self.owner.kb.connect() as db:
            now = stamp(db)
        if now == self.seen and now is not None:
            self.look()
            return
        self.seen = now
        self.rows = {}
        if self.data is None:
            self.data = outfit.read(self.folder)
            self.show_pictures.setChecked(self.data['pictures'])    # signals on: the switch draws itself from them
            outfit.trim(self.folder)
        self.list_saved()
        self.places.blockSignals(True)
        self.places.setCurrentRow([n for n, _ in outfit.SLOTS].index(self.slot))
        self.places.blockSignals(False)
        self.open_slot(self.slot)

    def of(self, slot):
        if slot not in self.rows:
            self.rows[slot] = outfit.pieces(self.owner.kb, slot)
        return self.rows[slot]

    def worn(self):
        """{place: record} for what is picked and still in the records."""
        found = {}
        for slot, name in self.data['now'].items():
            row = next((r for r in self.of(slot) if r['name'] == name), None)
            if row is not None:
                found[slot] = row
        return {s: found[s] for s, _ in outfit.SLOTS if s in found}

    def remember(self):
        """Written to disk unless private mode is on."""
        if private_mode(self.owner):
            return True
        try:
            outfit.write(self.folder, self.data)
            return True
        except (OSError, ValueError):
            self.say('That could not be saved on this PC. It stays until Nexus closes.')
            return False

    def say(self, text):
        self.about.setText(text)

    # ---- choosing ----

    def open_slot(self, slot):
        if self.data is None:
            return
        self.slot = slot
        self.weight.setVisible(outfit.KINDS[slot].startswith('Char_Armor'))
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.fill()
        self.draw()

    def fill(self):
        if self.data is None:
            return
        rows = self.of(self.slot)
        kind = self.weight.currentData() if outfit.KINDS[self.slot].startswith('Char_Armor') else ''
        shown = outfit.matching(rows, self.search.text(), kind)
        self.gallery.clear()
        self.items = {}
        self.waiting = {u: [w for w in v if w[0] != 'card'] for u, v in self.waiting.items()}
        empty = as_icon(blank(CARD, 'No picture'))
        for row in shown:
            item = QListWidgetItem(empty, row['name'])
            item.setData(NAME, row['name'])
            item.setToolTip('\n'.join([row['name'], *outfit.piece_lines(row)]))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            item.setSizeHint(QSize(CARD.width() + 14, CARD.height() + 60))
            self.gallery.addItem(item)
            self.items[row['name']] = (item, row['_picture'], False)
            if row['name'] == self.data['now'].get(self.slot):
                self.gallery.setCurrentItem(item)
        if not rows:
            self.count.setText('No records for this yet. Go to Knowledge and press Update all knowledge.')
        else:
            self.count.setText(f'{len(shown)} of {len(rows)}. Click one to put it on.')
        self.gallery.doItemsLayout()
        if self.gallery.currentItem():
            self.gallery.scrollToItem(self.gallery.currentItem())
        QTimer.singleShot(0, self.look)

    def wear(self, name):
        if self.data is None:
            return
        if name:
            self.data['now'][self.slot] = name
        else:
            self.data['now'].pop(self.slot, None)
            self.gallery.setCurrentItem(None)
        self.say('')
        self.remember()
        self.draw()

    def strip(self):
        if self.data is None:
            return
        self.data['now'] = {}
        self.gallery.setCurrentItem(None)
        self.remember()
        self.draw()

    def list_saved(self):
        text = self.saved.currentText()
        self.saved.clear()
        self.saved.addItems(sorted(self.data['saved'], key=str.casefold))
        self.saved.setCurrentIndex(self.saved.findText(text))
        self.saved.setEditText(text)

    def save_outfit(self):
        if self.data is None:
            return
        name = self.saved.currentText().strip()
        if not name or not self.data['now']:
            self.say('Pick something to wear and give the outfit a name first.')
            return
        if name not in self.data['saved'] and len(self.data['saved']) >= outfit.MAX_OUTFITS:
            self.say('That is as many outfits as I keep. Delete one first.')
            return
        self.data['saved'][name] = dict(self.data['now'])
        self.list_saved()
        if self.remember():
            self.say('Private mode: it is kept until Nexus closes.' if private_mode(self.owner) else f'Saved {name}.')

    def open_outfit(self, name):
        if self.data is None or name not in self.data['saved']:
            return
        self.data['now'] = dict(self.data['saved'][name])
        gone = [n for s, n in self.data['now'].items() if not any(r['name'] == n for r in self.of(s))]
        self.say('No longer in the records: ' + ', '.join(gone) if gone else '')
        self.remember()
        self.open_slot(self.slot)

    def delete_outfit(self):
        if self.data is None:
            return
        name = self.saved.currentText().strip()
        if self.data['saved'].pop(name, None) is None:
            self.say('Pick a saved outfit to delete.')
            return
        self.saved.setEditText('')
        self.list_saved()
        self.remember()
        self.say(f'Deleted {name}.')

    def pictures_switched(self, on):
        if self.data is None:
            return
        self.data['pictures'] = bool(on)
        self.remember()
        if not on:
            self.pictures.stop()
        self.fill()
        self.draw()

    # ---- drawing ----

    def draw(self):
        worn = self.worn()
        self.waiting = {u: [w for w in v if w[0] == 'card'] for u, v in self.waiting.items()}
        for at in range(self.places.count()):
            item = self.places.item(at)
            slot = item.data(NAME)
            row = worn.get(slot)
            item.setText(f'{slot}\n{row["name"] if row else "nothing"}')
            item.setIcon(as_icon(blank(SMALL, '')))
            if row:
                self.picture(row['_picture'], ('place', at), SMALL)
        row = worn.get(self.slot)
        self.piece_title.setText(row['name'] if row else self.slot)
        self.piece.setText('\n'.join(outfit.piece_lines(row)) if row else 'Nothing picked for this place.')
        self.off.setVisible(row is not None)
        self.photo.setVisible(row is not None)
        if row:
            self.photo.setPixmap(blank(BIG, 'No picture'))
            self.picture(row['_picture'], ('big', row['_picture']), BIG)
        self.totals.setText('\n'.join(outfit.summary(worn)))
        stops = []
        for place, things in outfit.shopping(worn):
            stops.append(place or 'Not reported in a shop (loot, reward or another player)')
            stops.extend(f'   {name}' + (f'  {money(price)}' if price is not None else '') for _, name, price in things)
        self.buy.setText('\n'.join(stops))
        self.buy_title.setVisible(bool(stops))
        self.buy.setVisible(bool(stops))

    def picture(self, url, spot, size):
        """Show the picture now when it is saved, else ask for it."""
        if not url or not self.data['pictures']:
            return
        path = outfit.cached(self.folder, url)
        if path.is_file():
            self.place(spot, url, load(path, size))
            return
        if private_mode(self.owner):                  # nothing is fetched; saved pictures still show
            return
        spots = self.waiting.setdefault(url, [])
        if (spot[0], spot[1]) not in [(s[0], s[1]) for s in spots]:
            spots.append((*spot, size))
        self.pictures.want(url)
        self.timer.start()

    def place(self, spot, url, made):
        if made is None:
            return
        kind, key = spot[0], spot[1]
        if kind == 'card' and key in self.items:
            self.items[key][0].setIcon(as_icon(made))
        elif kind == 'place' and self.places.item(key):
            self.places.item(key).setIcon(as_icon(made))
        elif kind == 'big':
            row = self.worn().get(self.slot)
            if row and row['_picture'] == url:
                self.photo.setPixmap(made)

    def look(self):
        """Pictures for the cards that can be seen, and no others."""
        if self.data is None or not self.isVisible():
            return
        view = self.gallery.viewport().rect().adjusted(0, -CARD.height(), 0, CARD.height())
        for name, (item, url, done) in list(self.items.items()):
            if not done and url and self.data['pictures'] and view.intersects(self.gallery.visualItemRect(item)):
                if outfit.cached(self.folder, url).is_file():
                    self.items[name] = (item, url, True)
                self.picture(url, ('card', name), CARD)

    def collect(self):
        for url in self.pictures.take():
            for spot in self.waiting.pop(url, ()):
                self.place(spot, url, load(outfit.cached(self.folder, url), spot[2]))
                if spot[0] == 'card' and spot[1] in self.items:
                    item = self.items[spot[1]][0]
                    self.items[spot[1]] = (item, url, True)
        if self.pictures.idle():
            self.timer.stop()
