"""Qt rendering of `glance.Readout`: a banner plus fixed large tiles, sized for reading from a second monitor."""
from PySide6.QtCore import QRect,Qt
from PySide6.QtWidgets import QFrame,QGridLayout,QHBoxLayout,QLabel,QSizePolicy,QVBoxLayout
from .glance import TILES,WORDS,readout,text_sizes
from .motion_qt import Fade
from .theme import COLORS,glance_stylesheet


class GlanceTile(QFrame):
    def __init__(self,label,parent=None):
        super().__init__(parent)
        self.setObjectName('glanceTile');layout=QVBoxLayout(self);layout.setContentsMargins(10,6,10,6);layout.setSpacing(0)
        self.label=QLabel(label);self.value=QLabel('—');self.word=QLabel('')
        self.value.setWordWrap(True);self.value.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        # Text size follows the strip width, so the text must not widen the strip in turn (that would feed back and
        # push the window off the monitor): labels ignore their text width and clip instead.
        for w in (self.label,self.value,self.word):
            w.setStyleSheet('background: transparent; border: none;');w.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred);layout.addWidget(w)
        self.level=None;self.sizes=text_sizes(0,False)

    def show_value(self,value,level,sizes=None,value_size=None):
        if sizes is not None:self.sizes=sizes
        size=value_size or self.sizes['value']
        self.value.setText(value);self.word.setText(WORDS.get(level,''));self.level=level
        self.setStyleSheet(f'QFrame#glanceTile {{ {glance_stylesheet(level)} }}')
        colour=COLORS['text' if level=='info' else level]
        self.label.setStyleSheet(f"background: transparent; border: none; color: {COLORS['muted']}; font-size: {self.sizes['label']}px;")
        self.value.setStyleSheet(f'background: transparent; border: none; color: {colour}; font-size: {size}px; font-weight: bold;')
        self.word.setStyleSheet(f"background: transparent; border: none; color: {colour}; font-size: {self.sizes['word']}px; font-weight: bold;")


class GlanceStrip(QFrame):
    """Banner (level word + headline) over a row of four tiles plus the warning lights; `show_readout` is the only update
    path. The four tiles take the scene's readings; a change of tiles fades unless `still` is set."""
    def __init__(self,parent=None):
        super().__init__(parent)
        outer=QVBoxLayout(self);outer.setContentsMargins(0,4,0,4);outer.setSpacing(6)
        banner=QHBoxLayout();outer.addLayout(banner)
        self.badge=QLabel('');self.badge.setMinimumWidth(130);self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.headline=QLabel('');self.headline.setWordWrap(True)
        self.badge.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Preferred)
        self.headline.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        banner.addWidget(self.badge);banner.addWidget(self.headline,1)
        grid=QGridLayout();grid.setSpacing(8);outer.addLayout(grid)
        self.slots=tuple(GlanceTile(label) for _,label in TILES);self.tiles=dict(zip((key for key,_ in TILES),self.slots))   # key shown -> tile
        self.lights=GlanceTile('Game warning lights')
        for column,tile in enumerate((*self.slots,self.lights)):grid.addWidget(tile,0,column);grid.setColumnStretch(column,1)
        self.fade=Fade(self);self.still=False;self.large=False;self.scale=1.0;self.current=None;self.sizes=None
        self.show_readout(readout('Not connected',{},False))

    def set_large(self,large):
        """Glance view: bigger numbers when the tabs are hidden, growing with the window width."""
        self.large=bool(large)
        if self.current is not None:self.show_readout(self.current)

    def set_scale(self,scale):
        """The user's glance-view size step (glance.SCALES)."""
        self.scale=scale
        if self.current is not None:self.show_readout(self.current)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        # Re-render only when the computed size changes, so a style change cannot loop through resizes.
        if self.current is not None and text_sizes(self.width(),self.large,self.scale)!=self.sizes:self.show_readout(self.current)

    def show_readout(self,result):
        keys=tuple(t.key for t in result.tiles)
        if keys!=tuple(self.tiles):
            if self.isVisible() and not self.still:
                area=QRect(self.slots[0].geometry().topLeft(),self.slots[-1].geometry().bottomRight())
                self.fade.start(self.grab(area),area,COLORS['accent'])
            self.tiles=dict(zip(keys,self.slots))
        self.current=result;self.sizes=sizes=text_sizes(self.width(),self.large,self.scale);size=sizes['value']
        self.badge.setText(result.word)
        self.badge.setStyleSheet(f"{glance_stylesheet(result.level)} font-size: {sizes['banner']}px; font-weight: bold; padding: 6px;")
        self.badge.setMinimumWidth(max(130,self.badge.fontMetrics().horizontalAdvance('NO SIGNAL')+30))
        self.headline.setText(result.headline)
        self.headline.setStyleSheet(f"font-size: {sizes['banner']}px; font-weight: bold; color: {COLORS[result.level]};")
        for tile in result.tiles:
            slot=self.tiles[tile.key];slot.label.setText(tile.label)
            # Words such as "Front 32%" need smaller text than a number to fit the same tile.
            slot.show_value(tile.value,tile.level,sizes,max(16,size*2//3) if len(tile.value)>6 else None)
        if result.level in ('off','stale'):self.lights.show_value('—',result.level,sizes)
        elif result.warnings:
            names=', '.join(name.replace('_',' ').upper() for name,_ in result.warnings[:3])+(' …' if len(result.warnings)>3 else '')
            self.lights.show_value(names,result.warnings[0][1],sizes,max(16,size//2))
        else:self.lights.show_value('None','ok',sizes)
        self.setAccessibleDescription(result.headline)
