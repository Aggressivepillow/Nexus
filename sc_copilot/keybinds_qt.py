"""Ship controls cheat sheet window for the second monitor. Logic lives in keybinds.py; nothing is sent to the game."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTextBrowser,
                               QVBoxLayout, QWidget)
from . import keybinds
from .core import DATA
from .theme import COLORS

FOLLOW_MS=5000
STYLE=('h2{{margin:0}} h3{{margin:10px 0 2px 0; color:{accent}}} td.a{{padding-right:12px}} td.k{{font-weight:bold; color:{caution}}}'
       ' p.n{{color:{muted}}} body{{font-size:{size}px}}')


class KeybindSheet(QWidget):
    """Separate top-level window so it can sit on the upper monitor. Follows the live ship (official telemetry) when
    one is reported, otherwise the ship typed here or the declared /profile ship."""
    def __init__(self,window):
        super().__init__(window,Qt.WindowType.Window)   # own window, closes with Nexus
        self.w=window;self.last_key=None
        self.setWindowTitle('Nexus - ship controls');self.resize(1200,760)
        layout=QVBoxLayout(self);row=QHBoxLayout();layout.addLayout(row)
        self.ship=QLineEdit();self.ship.setMaxLength(80);self.ship.setPlaceholderText('Ship (blank: live ship, then your declared ship)')
        self.ship.returnPressed.connect(lambda:self.refresh(True));row.addWidget(self.ship,1)
        self.follow=QCheckBox('Follow live ship');self.follow.setChecked(True);row.addWidget(self.follow)
        row.addWidget(QLabel('Text'));self.size=QSpinBox();self.size.setRange(12,32);self.size.setValue(18)
        self.size.valueChanged.connect(lambda _:self.refresh(True));row.addWidget(self.size)
        row.addWidget(QLabel('Columns'));self.columns=QSpinBox();self.columns.setRange(1,4);self.columns.setValue(3)
        self.columns.valueChanged.connect(lambda _:self.refresh(True));row.addWidget(self.columns)
        files=QHBoxLayout();layout.addLayout(files)
        for label,fn in (('Reload',lambda:self.refresh(True)),('Choose keybind file',self.choose_file),
                         ('Use newest export',lambda:self.set_option('file','')),('Choose defaults file (optional)',self.choose_defaults),
                         ('Clear defaults',lambda:self.set_option('defaults',''))):
            b=QPushButton(label);b.clicked.connect(fn);files.addWidget(b)
        self.view=QTextBrowser();self.view.setOpenLinks(False);layout.addWidget(self.view,1)
        self.status=QLabel('');self.status.setWordWrap(True);layout.addWidget(self.status)
        self.timer=QTimer(self);self.timer.setInterval(FOLLOW_MS);self.timer.timeout.connect(self.refresh);self.timer.start()
        self.refresh(True)

    def live_ship(self):
        """Knowledge-base name for the ship class in fresh official telemetry, else ''."""
        state=getattr(self.w,'live_state',None)
        if state is None or not self.follow.isChecked():return '',None
        try:_,values,fresh=state.snapshot()
        except (AttributeError,TypeError,ValueError):return '',None
        if not fresh or not isinstance(values,dict) or not values.get('ship_class'):return '',None
        from .ship_catalog import by_class
        row=by_class(self.w.kb,values['ship_class'])
        return ((row.get('name') or '')[:80],row) if row else (str(values['ship_class'])[:80],None)

    def current_ship(self):
        typed=self.ship.text().strip()
        if typed:return typed,keybinds.ship_record(self.w.kb,typed),'typed'
        live,row=self.live_ship()
        if live:return live,row,'live'
        declared=keybinds.declared_ship(self.w.kb)
        return declared,keybinds.ship_record(self.w.kb,declared),'declared' if declared else 'none'

    def refresh(self,force=False):
        if not self.isVisible() and not force:return
        ship,record,origin=self.current_ship()
        key=(ship,self.size.value(),self.columns.value())
        if not force and key==self.last_key:return
        self.last_key=key
        sheet=keybinds.build(DATA,ship,record,manual=keybinds.manual_notes(self.w.kb))
        self.view.document().setDefaultStyleSheet(STYLE.format(size=self.size.value(),**COLORS))
        self.view.setHtml(keybinds.render_html(sheet,self.columns.value()))
        where={'live':'from live telemetry','typed':'typed here','declared':'your declared ship','none':'no ship known'}[origin]
        self.status.setText(f'Ship: {ship or "none"} ({where}). Read-only cheat sheet; it never presses keys or changes game settings.')

    def set_option(self,key,value):
        try:keybinds.set_option(DATA,key,value)
        except (OSError,ValueError) as exc:
            self.status.setText(str(exc) if isinstance(exc,ValueError) else f'Not saved ({type(exc).__name__}).');return
        self.refresh(True)

    def choose_file(self):
        start=keybinds.find_sources(keybinds.game_dir(DATA))
        path,_=QFileDialog.getOpenFileName(self,'Choose an exported Star Citizen keybind file',str(start[0].parent) if start else '','XML (*.xml)')
        if path:self.set_option('file',path)

    def choose_defaults(self):
        path,_=QFileDialog.getOpenFileName(self,'Choose an extracted defaultProfile.xml (text XML)','','XML (*.xml)')
        if path:self.set_option('defaults',path)


def open_sheet(window):
    existing=getattr(window,'keybind_sheet',None)
    if existing is None:
        existing=KeybindSheet(window);window.keybind_sheet=existing
    existing.show();existing.raise_();existing.activateWindow();existing.refresh(True)
    return existing
