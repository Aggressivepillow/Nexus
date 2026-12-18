"""Qt rendering of `glance.Readout`: a banner plus fixed large tiles, sized for reading from a second monitor."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame,QGridLayout,QHBoxLayout,QLabel,QVBoxLayout
from .glance import TILES,WORDS,readout
from .theme import COLORS,glance_stylesheet


class GlanceTile(QFrame):
    def __init__(self,label,parent=None):
        super().__init__(parent)
        self.setObjectName('glanceTile');layout=QVBoxLayout(self);layout.setContentsMargins(10,6,10,6);layout.setSpacing(0)
        self.label=QLabel(label);self.value=QLabel('—');self.word=QLabel('')
        self.value.setWordWrap(True);self.value.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        for w in (self.label,self.value,self.word):w.setStyleSheet('background: transparent; border: none;');layout.addWidget(w)
        self.level=None;self.text_size=30

    def show_value(self,value,level,text_size=None):
        if text_size is not None:self.text_size=text_size
        self.value.setText(value);self.word.setText(WORDS[level]);self.level=level
        self.setStyleSheet(f'QFrame#glanceTile {{ {glance_stylesheet(level)} }}')
        colour=COLORS[level]
        self.label.setStyleSheet(f"background: transparent; border: none; color: {COLORS['muted']}; font-size: {max(13,self.text_size//2)}px;")
        self.value.setStyleSheet(f'background: transparent; border: none; color: {colour}; font-size: {self.text_size}px; font-weight: bold;')
        self.word.setStyleSheet(f'background: transparent; border: none; color: {colour}; font-size: 13px; font-weight: bold;')


class GlanceStrip(QFrame):
    """Banner (level word + headline) over a fixed row of tiles; `show_readout` is the only update path."""
    def __init__(self,parent=None):
        super().__init__(parent)
        outer=QVBoxLayout(self);outer.setContentsMargins(0,4,0,4);outer.setSpacing(6)
        banner=QHBoxLayout();outer.addLayout(banner)
        self.badge=QLabel('');self.badge.setMinimumWidth(130);self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.headline=QLabel('');self.headline.setWordWrap(True)
        banner.addWidget(self.badge);banner.addWidget(self.headline,1)
        grid=QGridLayout();grid.setSpacing(8);outer.addLayout(grid)
        self.tiles={key:GlanceTile(label) for key,label in TILES}
        self.lights=GlanceTile('Warning lights')
        for column,tile in enumerate((*self.tiles.values(),self.lights)):grid.addWidget(tile,0,column);grid.setColumnStretch(column,1)
        self.large=False;self.current=None
        self.show_readout(readout('Not connected',{},False))

    def set_large(self,large):
        """Glance view: bigger numbers when the tabs are hidden."""
        self.large=bool(large)
        if self.current is not None:self.show_readout(self.current)

    def show_readout(self,result):
        self.current=result;size=44 if self.large else 30
        self.badge.setText(result.word)
        self.badge.setStyleSheet(f"{glance_stylesheet(result.level)} font-size: {22 if self.large else 18}px; font-weight: bold; padding: 6px;")
        self.headline.setText(result.headline)
        self.headline.setStyleSheet(f'font-size: {22 if self.large else 18}px; font-weight: bold; color: {COLORS[result.level]};')
        for tile in result.tiles:self.tiles[tile.key].show_value(tile.value,tile.level,size)
        if result.level in ('off','stale'):self.lights.show_value('—',result.level,size)
        elif result.warnings:
            names=', '.join(name.replace('_',' ').upper() for name,_ in result.warnings[:3])+(' …' if len(result.warnings)>3 else '')
            self.lights.show_value(names,result.warnings[0][1],max(16,size//2))
        else:self.lights.show_value('None','ok',size)
        self.setAccessibleDescription(result.headline)
