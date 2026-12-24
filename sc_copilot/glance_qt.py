"""Qt rendering of `glance.Readout`: a banner plus fixed large tiles, sized for reading from a second monitor."""
import math
import re
import time
from PySide6.QtCore import QRect,QRectF,Qt
from PySide6.QtGui import QColor,QPainter,QPainterPath,QPen
from PySide6.QtWidgets import QFrame,QGridLayout,QHBoxLayout,QLabel,QSizePolicy,QStyle,QStyleOption,QVBoxLayout
from .glance import TILES,WORDS,readout,text_sizes
from .motion import Glide
from .motion_qt import Fade,ticker
from .paint_qt import NO_PEN,bar,blend
from .theme import COLORS,glance_stylesheet


PERCENT=re.compile(r'(\d+)%')

def restyle(widget,css):
    """Setting a stylesheet makes Qt lay the widget out again even when nothing changed, so skip that."""
    if widget.styleSheet()!=css:widget.setStyleSheet(css)


class GlanceTile(QFrame):
    """One reading on a rounded card. Colours melt from one level to the next, a gauge under percentages glides, and a
    critical tile breathes. The strip's timer drives all of it; the words always show the reported value at once."""
    def __init__(self,label,parent=None):
        super().__init__(parent)
        self.setObjectName('glanceTile');layout=QVBoxLayout(self);layout.setContentsMargins(16,7,10,13);layout.setSpacing(0)
        self.label=QLabel(label);self.value=QLabel('—');self.word=QLabel('')
        self.value.setWordWrap(True);self.value.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        # Text size follows the strip width, so the text must not widen the strip in turn (that would feed back and
        # push the window off the monitor): labels ignore their text width and clip instead.
        for w in (self.label,self.value,self.word):
            w.setStyleSheet('background: transparent; border: none;');w.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred);layout.addWidget(w,1 if w is self.value else 0)
        self.level=None;self.sizes=text_sizes(0,False);self.goal=None;self.gauge=Glide(0.5);self.ink=self.fill=None;self.beat=0.0

    def colours(self):return QColor(COLORS['accent' if self.level=='info' else self.level or 'off']),QColor(COLORS[{'caution':'caution_bg','critical':'critical_bg'}.get(self.level,'surface')])

    def show_value(self,value,level,sizes=None,value_size=None,snap=True):
        if sizes is not None:self.sizes=sizes
        size=value_size or self.sizes['value'];found=PERCENT.search(value);self.goal=int(found[1]) if found else None
        self.value.setText(value);self.word.setText(WORDS.get(level,''));self.level=level
        colour=COLORS['text' if level=='info' else level]
        restyle(self.label,f"background: transparent; border: none; color: {COLORS['muted']}; font-size: {self.sizes['label']}px;")
        restyle(self.value,f'background: transparent; border: none; color: {colour}; font-size: {size}px; font-weight: bold;')
        restyle(self.word,f"background: transparent; border: none; color: {colour}; font-size: {self.sizes['word']}px; font-weight: bold;")
        if snap or self.ink is None:self.settle()
        self.update()

    def settle(self):self.ink,self.fill=self.colours();self.gauge.to(self.goal,0,True);self.beat=0.0

    def step(self,dt,now):
        """Move one frame. True while there is more to move."""
        ink,fill=self.colours();k=1-math.exp(-dt*9);self.ink=blend(self.ink,ink,k) if self.far(self.ink,ink) else ink;self.fill=blend(self.fill,fill,k) if self.far(self.fill,fill) else fill
        shown=self.gauge.to(self.goal,dt);moving=shown is not None and abs(shown-self.goal)>0.1 or self.ink!=ink or self.fill!=fill
        critical=self.level=='critical';self.beat=0.5+0.5*math.sin(now*5) if critical else 0.0
        if moving or critical:self.update()
        return moving or critical

    @staticmethod
    def far(a,b):return max(abs(x-y) for x,y in zip(a.getRgb(),b.getRgb()))>5   # Below this, rounding would stop the blend short.

    def paintEvent(self,_):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);box=QRectF(self.rect()).adjusted(1,1,-1,-1);shape=QPainterPath();shape.addRoundedRect(box,9,9)
        p.fillPath(shape,blend(self.fill,self.ink,0.16*self.beat));p.save();p.setClipPath(shape);p.fillRect(QRectF(box.x(),box.y(),5,box.height()),self.ink);p.restore()
        edge=blend(COLORS['border'],self.ink,0.25+0.75*self.beat if self.level in ('caution','critical') else 0.12);p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(edge,1+self.beat));p.drawPath(shape)
        if self.gauge.value is not None:bar(p,QRectF(box.x()+15,box.bottom()-9,box.width()-26,4),self.gauge.value/100,self.ink,track=COLORS['edge'])
        p.end()


class Headline(QLabel):
    """The banner's words. With word wrap off they stay on one line, cut short with the whole text on hover."""
    def setText(self,text):
        super().setText(text);self.setToolTip('' if self.wordWrap() else text)
    def paintEvent(self,event):
        if self.wordWrap():return super().paintEvent(event)
        p=QPainter(self);self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget,self._option(),p,self)
        p.setPen(self.palette().color(self.foregroundRole()));box=self.contentsRect()
        p.drawText(box,int(self.alignment()),self.fontMetrics().elidedText(self.text(),Qt.TextElideMode.ElideRight,box.width()))
    def _option(self):
        option=QStyleOption();option.initFrom(self);return option


class GlanceStrip(QFrame):
    """Banner (level word + headline) over a row of four tiles plus the warning lights; `show_readout` is the only update
    path. The four tiles take the scene's readings; a change of tiles fades unless `still` is set."""
    def __init__(self,parent=None):
        super().__init__(parent)
        outer=QVBoxLayout(self);outer.setContentsMargins(0,4,0,4);outer.setSpacing(6)
        banner=QHBoxLayout();outer.addLayout(banner);self.banner=banner
        self.badge=QLabel('');self.badge.setMinimumWidth(130);self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.headline=Headline('');self.headline.setWordWrap(True)
        self.badge.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Preferred)
        self.headline.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.crime=QLabel('');self.crime.setAlignment(Qt.AlignmentFlag.AlignCenter);self.crime.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Preferred)
        banner.addWidget(self.badge);banner.addWidget(self.headline,1);banner.addWidget(self.crime)   # the banner stays on every tab
        grid=QGridLayout();grid.setSpacing(8);outer.addLayout(grid);self.grid=grid
        self.slots=tuple(GlanceTile(label) for _,label in TILES);self.tiles=dict(zip((key for key,_ in TILES),self.slots))   # key shown -> tile
        self.lights=GlanceTile('Warning lights')
        for column,tile in enumerate((*self.slots,self.lights)):grid.addWidget(tile,0,column);grid.setColumnStretch(column,1)
        self.fade=Fade(self);self.still=False;self.timer=ticker(self,self.step);self.at=0.0;self.large=False;self.scale=1.0;self.current=None;self.sizes=None
        self.show_readout(readout('Not connected',{},False))

    def set_large(self,large):
        """Glance view: bigger numbers when the tabs are hidden, growing with the window width."""
        self.large=bool(large)
        if self.current is not None:self.show_readout(self.current)

    def fold(self,on):
        """Hide the tiles and keep the banner."""
        for tile in (*self.slots,self.lights):tile.setVisible(not on)

    def hold_badge(self):
        """Wide enough for every level word, so the headline beside it stays put when the word changes."""
        self.badge.ensurePolished();font=self.badge.fontMetrics();self.badge.setMinimumWidth(max(130,max(font.horizontalAdvance(w) for w in WORDS.values())+40))

    def show_crime(self,crime,sizes):
        """CrimeStat on every tab. A dash means the game has not reported it; it is never guessed."""
        level='off' if crime is None else 'ok' if crime==0 else 'caution' if crime<=2 else 'critical'
        self.crime.setText('CrimeStat —' if crime is None else f'CrimeStat {crime}')
        self.crime.setToolTip('The game has not reported your CrimeStat.' if crime is None else 'As the game last reported it.')
        restyle(self.crime,f"{glance_stylesheet(level)} font-size: {sizes['word']}px; font-weight: bold; padding: 6px;")   # smaller than the banner, or big text widens the strip
        self.crime.ensurePolished();self.crime.setMinimumWidth(self.crime.fontMetrics().horizontalAdvance('CrimeStat 10')+30)

    def recolour(self):
        """The theme changed: the same reading in the new colours, at once."""
        if self.current is None:return
        self.show_readout(self.current)
        for tile in (*self.slots,self.lights):tile.settle();tile.update()
    def set_scale(self,scale):
        """The user's glance-view size step (glance.SCALES)."""
        self.scale=scale
        if self.current is not None:self.show_readout(self.current)

    def step(self):
        """One frame for every tile; stops by itself once nothing moves."""
        now=time.monotonic();dt=max(0.0,min(0.1,now-self.at));self.at=now;moving=[tile.step(dt,now) for tile in (*self.slots,self.lights)]
        if not any(moving) or self.still or not self.isVisible():
            self.timer.stop()
            for tile in (*self.slots,self.lights):tile.settle();tile.update()

    def hideEvent(self,event):
        self.timer.stop();super().hideEvent(event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        # Re-render only when the computed size changes, so a style change cannot loop through resizes.
        if self.current is not None and text_sizes(self.width(),self.large,self.scale)!=self.sizes:self.show_readout(self.current)

    def show_readout(self,result):
        keys=tuple(t.key for t in result.tiles);snap=self.still or not self.isVisible();fresh=keys!=tuple(self.tiles)   # New tiles start on their value: gliding from another reading would mislead.
        if fresh:
            if self.isVisible() and not self.still:
                area=QRect(self.slots[0].geometry().topLeft(),self.slots[-1].geometry().bottomRight())
                self.fade.start(self.grab(area),area,COLORS['accent'])
            self.tiles=dict(zip(keys,self.slots))
        self.current=result;self.sizes=sizes=text_sizes(self.width(),self.large,self.scale);size=sizes['value']
        self.badge.setText(result.word)
        self.hold_badge()
        restyle(self.badge,f"{glance_stylesheet(result.level)} font-size: {sizes['banner']}px; font-weight: bold; padding: 6px;")
        self.badge.setMinimumWidth(max(130,self.badge.fontMetrics().horizontalAdvance('NO SIGNAL')+30))
        # Connection words change while Nexus starts and retries: one line, so nothing below moves. Flight alerts wrap.
        self.headline.setWordWrap(result.level not in ('off','stale'))
        self.headline.setText(result.headline.replace('_',' '))
        restyle(self.headline,f"font-size: {sizes['banner']}px; font-weight: bold; color: {COLORS[result.level]};")
        self.show_crime(result.crime,sizes)
        for tile in result.tiles:
            slot=self.tiles[tile.key];slot.label.setText(tile.label)
            # Words such as "Front 32%" need smaller text than a number to fit the same tile.
            slot.show_value(tile.value,tile.level,sizes,max(16,size*2//3) if len(tile.value)>6 else None,snap or fresh)
        if result.level in ('off','stale'):self.lights.show_value('—',result.level,sizes,snap=snap)
        elif result.warnings:
            names=', '.join(name.replace('_',' ').upper() for name,_ in result.warnings[:3])+(' …' if len(result.warnings)>3 else '')
            self.lights.show_value(names,result.warnings[0][1],sizes,max(16,size//2),snap)
        else:self.lights.show_value('None','ok',sizes,snap=snap)
        self.setAccessibleDescription(result.headline)
        if not snap and not self.timer.isActive():self.at=time.monotonic();self.timer.start()
