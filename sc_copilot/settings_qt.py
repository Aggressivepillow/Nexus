"""The main menu, cards and the Settings pages: a side menu with a search box, one subject per page, and each group of settings on its own card.

A page takes the same `addRow` calls as a QFormLayout. A row that is a section heading opens a new card, buttons in a row
share a line, and everything wraps, so the pages also fit a narrow window at the largest text size.
"""
from PySide6.QtCore import QPointF,QRect,QRectF,QSize,QTimer,Qt,Signal
from PySide6.QtGui import QColor,QFontMetrics,QLinearGradient,QPainter,QPainterPath,QPen
from PySide6.QtWidgets import (QAbstractButton,QCheckBox,QComboBox,QFrame,QFormLayout,QHBoxLayout,QLabel,QLayout,QLineEdit,QPushButton,QScrollArea,
                               QSizePolicy,QSlider,QStackedWidget,QToolButton,QVBoxLayout,QWidget)
from shiboken6 import isValid
from .motion_qt import Fade,animation,still
from .paint_qt import blend
from .theme import COLORS

WRAP=int(Qt.TextFlag.TextWordWrap|Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
PAGE_WIDTH=1080
COLUMNS=4;COLUMN_WIDTH=780;WIDEST=1700   # how many columns of cards, the width that earns another, the widest one gets

def spread(high,columns):
    """Which column each card goes in: reading order runs down, then right, with the tallest column as short as it can be."""
    def fill(cap):
        at,used,out=0,0,[]
        for height in high:
            if used and used+height>cap:at+=1;used=0
            used+=height;out.append(at)
        return out
    low,top=max(high,default=0),sum(high)
    while low<top:
        mid=(low+top)//2
        if fill(mid)[-1]<columns:top=mid
        else:low=mid+1
    return fill(low)

# Line icons on a 24 x 24 grid: each entry is a list of strokes, ('l', points) or ('e', x, y, width, height).
ICONS={
    'Character':[('e',8,3,8,8),('l',(4,21),(4,18),(8,15),(16,15),(20,18),(20,21))],
    'Crew':[('e',5.5,4,7,7),('l',(2.5,20),(2.5,17.5),(5.5,14.5),(12.5,14.5),(15.5,17.5),(15.5,20)),('l',(15,4.4),(17.6,5.6),(18.4,7.5),(17.6,9.4),(15,10.6)),('l',(17.5,14.8),(19.5,15.6),(21.5,17.8),(21.5,20))],
    'Voice':[('l',(4,9),(8,9),(13,5),(13,19),(8,15),(4,15),(4,9)),('l',(16,9),(17.5,12),(16,15)),('l',(19,6.5),(21.5,12),(19,17.5))],
    'Listening':[('l',(9,6),(9,12),(10.5,14),(13.5,14),(15,12),(15,6),(13.5,4),(10.5,4),(9,6)),('l',(5.5,11),(6.5,15),(9.5,17.5),(14.5,17.5),(17.5,15),(18.5,11)),('l',(12,17.5),(12,21))],
    'Audio devices':[('l',(4,17),(4,11),(6.5,6),(12,3.5),(17.5,6),(20,11),(20,17)),('l',(4,13.5),(7.5,13.5),(7.5,20),(4,20),(4,13.5)),('l',(20,13.5),(16.5,13.5),(16.5,20),(20,20),(20,13.5))],
    'Star Citizen':[('e',6.5,6.5,11,11),('l',(7,14.5),(3,18.5),(2.5,20.5),(5.5,20.5),(12,16.5),(18.5,10),(21.5,5),(20.5,2.8),(17.5,3.8),(14.8,6.6))],
    'Alerts':[('l',(12,3.5),(21.5,20),(2.5,20),(12,3.5)),('l',(12,9.5),(12,14.5)),('l',(12,17),(12,17.4))],
    'Memory':[('e',4,3,16,5),('l',(4,5.5),(4,18.5),(8,20.5),(16,20.5),(20,18.5),(20,5.5)),('l',(4,12),(8,14),(16,14),(20,12))],
    'Local AI':[('l',(12,2.5),(14,10),(21.5,12),(14,14),(12,21.5),(10,14),(2.5,12),(10,10),(12,2.5))],
    'Hardware':[('l',(6,6),(18,6),(18,18),(6,18),(6,6)),('l',(10,10),(14,10),(14,14),(10,14),(10,10)),*[('l',a,b) for n in (9,15) for a,b in (((n,2.5),(n,6)),((n,18),(n,21.5)),((2.5,n),(6,n)),((18,n),(21.5,n)))]],
    'Display':[('l',(3,4),(21,4),(21,16.5),(3,16.5),(3,4)),('l',(12,16.5),(12,20.5)),('l',(7.5,20.5),(16.5,20.5))],
    'Updates':[('l',(12,3),(12,15)),('l',(7,10),(12,15),(17,10)),('l',(4,16),(4,20.5),(20,20.5),(20,16))],
    'Commands':[('l',(4,6),(10,12),(4,18)),('l',(12.5,18.5),(20.5,18.5))],
    'Command deck':[('l',(12,2.5),(16,9),(16,14),(21,18),(21,20),(14.5,18.5),(12,21.5),(9.5,18.5),(3,20),(3,18),(8,14),(8,9),(12,2.5))],
    'Operations':[('l',(4,4),(10,4),(10,10),(4,10),(4,4)),('l',(14,4),(20,4),(20,10),(14,10),(14,4)),('l',(4,14),(10,14),(10,20),(4,20),(4,14)),('e',14,14,6,6)],
    'Settings':[('e',8.6,8.6,6.8,6.8),('l',(10.2,2.5),(13.8,2.5),(14.4,5.4),(16.6,6.7),(19.4,5.8),(21.2,8.9),(19,10.9),(19,13.1),(21.2,15.1),(19.4,18.2),(16.6,17.3),(14.4,18.6),(13.8,21.5),(10.2,21.5),(9.6,18.6),(7.4,17.3),(4.6,18.2),(2.8,15.1),(5,13.1),(5,10.9),(2.8,8.9),(4.6,5.8),(7.4,6.7),(9.6,5.4),(10.2,2.5))],
    'Diagnostics':[('l',(2.5,12),(7,12),(9.5,5),(14,19),(16.5,12),(21.5,12))],
    'Knowledge':[('l',(12,6),(9,4),(3,4),(3,18.5),(9,18.5),(12,20.5),(15,18.5),(21,18.5),(21,4),(15,4),(12,6)),('l',(12,6),(12,20.5))],
    'Loadout':[('l',(12,2.5),(16,9),(16,16),(12,19),(8,16),(8,9),(12,2.5)),('e',2,13,4,4),('e',18,13,4,4),('l',(6,15),(8,14.5)),('l',(18,15),(16,14.5)),('l',(10,19),(10,21.5)),('l',(14,19),(14,21.5))],
    'Outfit':[('l',(9,3.5),(4,6.5),(2.5,11),(6,12.5),(7,10.5),(7,20.5),(17,20.5),(17,10.5),(18,12.5),(21.5,11),(20,6.5),(15,3.5),(12,6),(9,3.5))],
    '3D view':[('l',(12,3),(20,7.5),(20,16.5),(12,21),(4,16.5),(4,7.5),(12,3)),('l',(4,7.5),(12,12),(20,7.5)),('l',(12,12),(12,21))],
    'Planner':[('e',3,15,5,5),('e',16,4,5,5),('l',(8,17.5),(15,17.5),(17.5,15),(15,12.5),(9,12.5),(6.5,10),(9,6.5),(16,6.5))],
    'Dashboards':[('l',(3.5,3),(3.5,20.5),(21,20.5)),('l',(8,16.5),(8,12)),('l',(12.5,16.5),(12.5,6)),('l',(17,16.5),(17,9))],
    'Performance':[('l',(3,17),(3.5,12),(7,7.5),(12,6),(17,7.5),(20.5,12),(21,17)),('l',(12,16),(16.5,10.5)),('e',10.5,14.5,3,3)],
    'Voice Training':[('l',(3,10),(3,14)),('l',(7.5,7),(7.5,17)),('l',(12,3.5),(12,20.5)),('l',(16.5,7),(16.5,17)),('l',(21,10),(21,14))],
    'Advanced':[*[('l',(3,y),(x-2.4,y)) for y,x in ((6,15),(12,8),(18,13))],*[('l',(x+2.4,y),(21,y)) for y,x in ((6,15),(12,8),(18,13))],*[('e',x-2.4,y-2.4,4.8,4.8) for y,x in ((6,15),(12,8),(18,13))]],
}


def draw_icon(p,name,rect,colour):
    """One menu icon, drawn as lines so it stays sharp at every text size and display scale."""
    k=rect.width()/24;path=QPainterPath()
    for kind,*parts in ICONS.get(name,()):
        if kind=='e':x,y,w,h=parts;path.addEllipse(QRectF(rect.x()+x*k,rect.y()+y*k,w*k,h*k));continue
        for i,(x,y) in enumerate(parts):
            point=QPointF(rect.x()+x*k,rect.y()+y*k);path.lineTo(point) if i else path.moveTo(point)
    p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor(colour),1.7*k,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin));p.drawPath(path)


class Switch(QCheckBox):
    """A check box drawn as a sliding switch. Its words wrap, which a plain check box cannot do."""
    def __init__(self,text='',parent=None):
        super().__init__(text,parent);self.k=0.0;self.anim=animation(self,150,self.slide)
        policy=QSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred);policy.setHeightForWidth(True);self.setSizePolicy(policy)
        self.setCursor(Qt.CursorShape.PointingHandCursor);self.toggled.connect(self.aim)
    def slide(self,k):self.k=float(k);self.update()
    def aim(self,on):
        self.anim.stop()
        if still() or not self.isVisible():return self.slide(1.0 if on else 0.0)
        self.anim.setStartValue(self.k);self.anim.setEndValue(1.0 if on else 0.0);self.anim.start()
    def track(self):h=max(20,round(self.fontMetrics().height()*0.95));return round(h*1.85),h
    def words(self,width):
        left=self.track()[0]+12;return self.fontMetrics().boundingRect(QRect(0,0,max(60,width-left),10000),WRAP,self.text())
    def hasHeightForWidth(self):return True
    def heightForWidth(self,width):return max(self.track()[1],self.words(width).height())+10
    def sizeHint(self):return QSize(self.track()[0]+14+self.fontMetrics().horizontalAdvance(self.text()),self.track()[1]+10)
    def minimumSizeHint(self):return QSize(self.track()[0]+90,self.track()[1]+10)
    def hitButton(self,point):return self.rect().contains(point)
    def paintEvent(self,_):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);w,h=self.track();lit=self.isEnabled()
        line=max(h,self.fontMetrics().height());box=QRectF(1,5+(line-h)/2,w-2,h)
        if self.height()<=self.track()[1]+self.fontMetrics().height():box.moveTop((self.height()-h)/2)
        off=QColor(COLORS['field']);on=QColor(COLORS['focus'] if lit else COLORS['border'])
        p.setBrush(blend(off,on,self.k));p.setPen(QPen(QColor(COLORS['title']) if self.hasFocus() else blend(QColor(COLORS['scroll']),on,self.k),1.2))
        p.drawRoundedRect(box,h/2,h/2);r=h/2-3.5;x=box.left()+h/2+(box.width()-h)*self.k
        p.setPen(Qt.PenStyle.NoPen);p.setBrush(blend(QColor(COLORS['muted']),QColor(COLORS['knob']),self.k) if lit else QColor(COLORS['disabled']));p.drawEllipse(QPointF(x,box.center().y()),r,r)
        p.setPen(QColor(COLORS['text'] if lit else COLORS['disabled']));p.setFont(self.font())
        p.drawText(QRect(w+12,0,self.width()-w-12,self.height()),WRAP,self.text());p.end()


class Slider(QWidget):
    """A slider with its value beside it. Has the parts of QSpinBox the window uses, and moves in the same steps."""
    valueChanged=Signal(int)
    def __init__(self,low,high,value,suffix='',step=1,words=None):
        super().__init__();self.step=step;self.suffix=suffix;self.words=words or {};self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        row=QHBoxLayout(self);row.setContentsMargins(0,0,0,0);row.setSpacing(12);self.bar=QSlider(Qt.Orientation.Horizontal);self.bar.setRange(low//step,high//step);self.bar.setPageStep(max(1,(high-low)//step//10));self.bar.setMinimumWidth(80)
        self.shown=QLabel();self.shown.setObjectName('sliderValue');self.shown.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter);row.addWidget(self.bar,1);row.addWidget(self.shown)
        self.setFocusProxy(self.bar);self.setValue(value);self.show_value();self.bar.valueChanged.connect(self.moved)
    def value(self):return self.bar.value()*self.step
    def setValue(self,value):self.bar.setValue(round(value/self.step))
    def minimum(self):return self.bar.minimum()*self.step
    def maximum(self):return self.bar.maximum()*self.step
    def text_for(self,value):return self.words.get(value,f'{value}{self.suffix}')
    def show_value(self):self.shown.setText(self.text_for(self.value()));self.bar.setAccessibleDescription(self.shown.text())
    def moved(self,_):self.show_value();self.valueChanged.emit(self.value())
    def setAccessibleName(self,name):super().setAccessibleName(name);self.bar.setAccessibleName(name)
    def setToolTip(self,text):super().setToolTip(text);self.bar.setToolTip(text)
    def room(self):self.shown.setMinimumWidth(max(self.shown.fontMetrics().horizontalAdvance(self.text_for(v)) for v in (self.minimum(),self.maximum(),*self.words))+4)
    def showEvent(self,event):super().showEvent(event);self.room()
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (event.Type.FontChange,event.Type.StyleChange) and hasattr(self,'shown'):self.room()


class QuietLabel(QLabel):
    """A one-line note that takes no room while it has nothing to say."""
    def __init__(self):super().__init__('');self.setObjectName('quiet');self.hide()
    def setText(self,text):super().setText(text);self.setVisible(bool(text))
    def clear(self):self.setText('')


class Fold(QWidget):
    """An explanation that opens when you ask for it, so a page stays short."""
    def __init__(self,title,text):
        super().__init__();self.setObjectName('fold');column=QVBoxLayout(self);column.setContentsMargins(0,0,0,0);column.setSpacing(0)
        self.head=QToolButton();self.head.setText(title);self.head.setCheckable(True);self.head.setArrowType(Qt.ArrowType.RightArrow);self.head.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.head.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);self.head.setMinimumWidth(80);self.head.setObjectName('foldHead');self.head.setCursor(Qt.CursorShape.PointingHandCursor);column.addWidget(self.head)
        self.body=QLabel(text);self.body.setObjectName('foldBody');self.body.setWordWrap(True);self.body.hide();column.addWidget(self.body);self.head.toggled.connect(self.turn)
    def turn(self,on):self.head.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow);self.body.setVisible(on)


class More(QWidget):
    """The rarely used buttons of a card, closed until you ask for them. Takes rows like a card."""
    def __init__(self):
        super().__init__();self.setObjectName('more');column=QVBoxLayout(self);column.setContentsMargins(20,0,20,16);column.setSpacing(4);self.count=0;self.searched=False
        self.head=QToolButton();self.head.setObjectName('moreHead');self.head.setCheckable(True);self.head.setArrowType(Qt.ArrowType.RightArrow);self.head.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.head.setCursor(Qt.CursorShape.PointingHandCursor);column.addWidget(self.head,0,Qt.AlignmentFlag.AlignLeft)
        self.body=Card(None);self.body.setObjectName('moreBody');self.body.form.setContentsMargins(0,4,0,0);self.body.hide();column.addWidget(self.body);self.head.toggled.connect(self.turn);self.head.clicked.connect(self.chosen)
    def add(self,*row):self.body.add(*row);self.count+=1;self.head.setText(f'Advanced ({self.count})')
    addWidget=add
    def turn(self,on):self.head.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow);self.body.setVisible(on)
    def chosen(self,_):self.searched=False
    def search(self,words):
        """Open for a search that finds one of these buttons, and close again after it. What the player opened stays open."""
        found=bool(words) and any(all(word in b.text().casefold() for word in words) for b in self.body.findChildren(QAbstractButton))
        if found and not self.head.isChecked():self.searched=True;self.head.setChecked(True)
        elif not found and self.searched:self.searched=False;self.head.setChecked(False)
    def room(self):"""Height the open buttons take.""";return 0 if self.body.isHidden() else self.body.height()+self.layout().spacing()


class Chips(QWidget):
    """Short entries as chips with a field to add one. `fit` returns the cleaned list, so a refused entry simply does not appear."""
    changed=Signal(list)
    def __init__(self,values,fit,hint,refused):
        super().__init__();self.fit=fit;self.refused=refused;self.values=list(values);column=QVBoxLayout(self);column.setContentsMargins(0,0,0,0);column.setSpacing(6)
        self.field=QLineEdit();self.field.setPlaceholderText(hint);self.field.setMaxLength(64);self.field.returnPressed.connect(self.add);column.addWidget(self.field)
        self.note=QLabel('');self.note.setObjectName('quiet');self.note.setWordWrap(True);self.note.hide();column.addWidget(self.note)
        self.holder=QWidget();self.holder.setObjectName('cardButtons');policy=QSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Minimum);policy.setHeightForWidth(True);self.holder.setSizePolicy(policy)
        self.flow=Flow(self.holder);column.addWidget(self.holder);self.draw()
    def setAccessibleName(self,name):super().setAccessibleName(name);self.field.setAccessibleName(name)
    def draw(self):
        while self.flow.count():widget=self.flow.takeAt(0).widget();widget.hide();widget.deleteLater()
        for value in self.values:
            chip=QPushButton(value+'  \u00d7');chip.setProperty('chip',True);chip.setToolTip(f'Remove "{value}"');chip.setAccessibleName(f'Remove {value}');chip.clicked.connect(lambda _=False,value=value:self.remove(value));self.flow.addWidget(chip)
        self.holder.setVisible(bool(self.values));self.flow.invalidate();self.holder.updateGeometry()
    def say(self,text):self.note.setText(text);self.note.setVisible(bool(text))
    def add(self):
        text=self.field.text().strip()
        if not text:return
        kept=self.fit([*self.values,text])
        if len(kept)==len(self.values):self.say(self.refused);return
        self.field.clear();self.say('');self.values=kept;self.draw();self.changed.emit(kept)
    def remove(self,value):
        self.values=[v for v in self.values if v!=value];self.draw();self.field.setFocus();self.changed.emit(list(self.values))


class Flow(QLayout):
    """Buttons side by side, going on to the next line when the card is too narrow."""
    def __init__(self,parent=None):
        super().__init__(parent);self.items=[];self.late=[];self.setContentsMargins(0,2,0,2);self.setSpacing(8)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.write)
    def addItem(self,item):self.items.append(item)
    def count(self):return len(self.items)
    def itemAt(self,i):return self.items[i] if 0<=i<len(self.items) else None
    def takeAt(self,i):return self.items.pop(i) if 0<=i<len(self.items) else None
    def expandingDirections(self):return Qt.Orientation(0)
    def hasHeightForWidth(self):return True
    def heightForWidth(self,width):return self.place(QRect(0,0,width,0),False)
    def setGeometry(self,rect):super().setGeometry(rect);self.place(rect,True)
    def sizeHint(self):return self.minimumSize()
    def minimumSize(self):
        size=QSize()
        for item in self.items:size=size.expandedTo(item.minimumSize())
        return QSize(min(size.width(),300),size.height()+4)   # A long button must not widen the page.
    @staticmethod
    def fold(item,width):
        """(the button's words, its size) in a line this wide: words that are too long for it go on below, instead of being cut off."""
        size=item.sizeHint();button=item.widget()
        if not isinstance(button,QPushButton):return None,size
        fm=button.fontMetrics();now=button.text().split('\n');frame=size.width()-max(map(fm.horizontalAdvance,now));lines=['']
        for word in ' '.join(now).split(' '):
            longer=(lines[-1]+' '+word) if lines[-1] else word
            if lines[-1] and frame+fm.horizontalAdvance(longer)>width:lines.append(word)
            else:lines[-1]=longer
        return '\n'.join(lines),QSize(frame+max(map(fm.horizontalAdvance,lines)),size.height()+(len(lines)-len(now))*fm.lineSpacing())
    def write(self):
        """Put the line breaks in once the layout is done: new words in the middle of it would leave the card with old heights."""
        late,self.late=self.late,[]
        for button,old,words in late:
            if isValid(button) and button.text()==old:button.setText(words)
    def place(self,rect,move):
        x,y,tall=rect.x(),rect.y()+2,0
        for item in self.items:
            words,size=self.fold(item,rect.width())
            if x>rect.x() and x+size.width()>rect.x()+rect.width():x,y,tall=rect.x(),y+tall+self.spacing(),0
            if move:
                button=item.widget()
                if words is not None and words!=button.text():self.late.append((button,button.text(),words));self.timer.start(0)
                item.setGeometry(QRect(x,y,min(size.width(),rect.width()),size.height()))
                if words is not None and not button.toolTip() and size.width()>rect.width():button.setToolTip(button.text())   # Its words are cut off here.
            x+=size.width()+self.spacing();tall=max(tall,size.height())
        return y+tall+2-rect.y()


class RowLabel(QLabel):
    """A setting's name. Asks for one line when there is room; a plain wrapping label asks for a narrow block."""
    def sizeHint(self):return QSize(self.fontMetrics().horizontalAdvance(self.text())+4,super().sizeHint().height())


class Card(QFrame):
    """One group of settings: its heading on top, the rows under a thin line."""
    def __init__(self,heading):
        super().__init__();self.setObjectName('card');self.title=heading.text() if heading else '';outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        if heading:outer.addWidget(heading)
        body=QWidget();body.setObjectName('cardBody');outer.addWidget(body);self.rows=0;self.extra=None;self.body=body;self.buttons=None;self.labels=[]
        self.form=QFormLayout(body);self.form.setContentsMargins(20,14,20,18);self.form.setVerticalSpacing(12);self.form.setHorizontalSpacing(22);self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows);self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    def more(self):
        """The card's Advanced part, at its bottom; made the first time something goes into it."""
        if self.extra is None:self.extra=More();self.layout().addWidget(self.extra);self.body.setVisible(self.rows>0)
        return self.extra
    def add(self,*row):
        self.rows+=1
        if self.extra is not None:self.body.setVisible(True)
        if len(row)==1 and isinstance(row[0],QPushButton):
            if self.buttons is None:
                holder=QWidget();holder.setObjectName('cardButtons');policy=QSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Minimum);policy.setHeightForWidth(True);holder.setSizePolicy(policy)
                self.buttons=Flow(holder);self.form.addRow(holder)
            self.buttons.addWidget(row[0]);return
        self.buttons=None;field=row[-1]
        if isinstance(field,QComboBox):   # A long choice must not make the page wider than the window.
            field.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);field.setMinimumContentsLength(12)
        if isinstance(field,QLabel) and not field.objectName():field.setObjectName('cardNote')
        if len(row)==2 and row[0]:
            if not field.accessibleName():field.setAccessibleName(row[0])
            label=RowLabel(row[0]);label.setWordWrap(True);label.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred);label.setBuddy(field);self.labels.append(label);self.form.addRow(label,field)
        else:self.form.addRow(field)
    def resizeEvent(self,event):
        """Labels beside their fields when there is room, above them when there is not."""
        super().resizeEvent(event);char=self.fontMetrics().averageCharWidth();wide=self.width()>=char*72
        policy=QFormLayout.RowWrapPolicy.DontWrapRows if wide else QFormLayout.RowWrapPolicy.WrapAllRows
        for label in self.labels:label.setFixedWidth(round(self.width()*0.36)) if wide else (label.setMinimumWidth(0),label.setMaximumWidth(16777215))
        if self.form.rowWrapPolicy()!=policy:self.form.setRowWrapPolicy(policy)
    def matches(self,words):
        """True when every word is in the card's title, labels, switches or buttons."""
        found=[self.title,*(w.text() for kind in (QLabel,QAbstractButton) for w in self.findChildren(kind))]
        text=' '.join(found).casefold();return all(word in text for word in words)


class CardColumn(QWidget):
    """Cards below each other, or in up to four columns side by side when there is room, so a wide screen is filled and
    shows more without scrolling. Fill it like a layout: a section heading opens the next card."""
    def __init__(self):
        super().__init__();self.setObjectName('cardColumn');self.setMaximumWidth(PAGE_WIDTH);self.cards=[];self.placed=None
        self.column=QVBoxLayout(self);self.column.setContentsMargins(0,0,0,0);self.column.setSpacing(16)
        row=QHBoxLayout();row.setSpacing(16);self.sides=[QVBoxLayout() for _ in range(COLUMNS)]
        for i,side in enumerate(self.sides):side.setSpacing(16);side.addStretch(1);row.addLayout(side,0 if i else 1)
        self.column.addLayout(row);self.column.addStretch(1)
    def addRow(self,*row):
        title=len(row)==1 and isinstance(row[0],QLabel) and row[0].objectName()=='sectionHeading'
        if title or not self.cards:
            self.cards.append(Card(row[0] if title else None));self.sides[0].insertWidget(self.sides[0].count()-1,self.cards[-1]);self.placed=None
            if len(self.cards)>1:self.setMaximumWidth(min(len(self.cards),COLUMNS)*WIDEST)
        if not title:self.cards[-1].add(*row)
    def more(self):return self.cards[-1].more()
    def addWidget(self,widget):self.addRow(widget)
    def addLayout(self,layout):self.addRow(layout)
    def two(self):
        """Room for two columns, each wide enough for a label beside its field, whatever the text size."""
        return len(self.cards)>1 and self.width()>=min(self.fontMetrics().averageCharWidth()*165,2*PAGE_WIDTH-200)   # large or unusual fonts still get two at full width
    def columns(self,visible):
        """How many columns fit the width now, never more than there are cards to show."""
        wanted=max(2 if self.two() else 1,min(COLUMNS,self.width()//COLUMN_WIDTH))
        widest=max((card.minimumSizeHint().width() for card in self.cards),default=1)
        return max(1,min(wanted,visible,(self.width()+16)//(max(1,widest)+16)))
    def arrange(self):
        """Put each card in its column: reading order runs down the left, then the next, at the most even split."""
        if not self.cards:return
        hidden=[card.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide) and card.isHidden() for card in self.cards]
        count=self.columns(len(hidden)-sum(hidden));spare=max(0,self.width()-PAGE_WIDTH) if count==1 else 0
        margins=self.column.contentsMargins()
        if margins.left()!=spare//2:self.column.setContentsMargins(spare//2,0,spare-spare//2,0)
        places=[0]*len(self.cards)
        if count>1:
            wide=(self.width()-16*(count-1))//count
            places=spread([0 if gone else max(card.heightForWidth(wide),card.sizeHint().height())-(card.extra.room() if card.extra else 0)+16 for card,gone in zip(self.cards,hidden)],count)
        if (count,places)==self.placed:return
        self.placed=(count,places)
        for card,place in zip(self.cards,places):
            for side in self.sides:side.removeWidget(card)
            side=self.sides[place];side.insertWidget(side.count()-1,card)
        row=self.column.itemAt(self.column.count()-2).layout();row.setSpacing(16 if count>1 else 0)
        for i in range(COLUMNS):row.setStretch(i,1 if i<count else 0)
    def resizeEvent(self,event):super().resizeEvent(event);self.arrange()
    def showEvent(self,event):super().showEvent(event);self.arrange()
    def minimumSizeHint(self):
        """One column's width, so a window made narrower can go back to one column."""
        hint=super().minimumSizeHint()
        width=max((card.minimumSizeHint().width() for card in self.cards),default=hint.width())
        return QSize(width,hint.height())


def card_page(page):
    """Fill a plain page widget with a centred column of cards."""
    outer=QHBoxLayout(page);outer.setContentsMargins(4,8,14,14);column=CardColumn();outer.addWidget(column,1);outer.setAlignment(column,Qt.AlignmentFlag(0));return column


class SettingsPage(QScrollArea):
    """One subject. Takes rows like a form; `cards` holds its groups."""
    def __init__(self,title,summary):
        super().__init__();self.setWidgetResizable(True);self.setObjectName('settingsPage')
        page=QWidget();page.setObjectName('settingsCanvas');column=card_page(page);page.layout().setContentsMargins(22,14,18,18);self.cards=column.cards;self.column=column;self.addRow=column.addRow;self.addWidget=column.addWidget
        name=QLabel(title);name.setObjectName('pageTitle');about=QLabel(summary);about.setObjectName('quiet');about.setWordWrap(True)
        top=QVBoxLayout();top.setSpacing(2);top.addWidget(name);top.addWidget(about);column.column.insertLayout(0,top);self.setWidget(page)
    def filter(self,words):
        """Show the cards that hold these words; how many there are."""
        shown=0
        for card in self.cards:hit=card.matches(words);card.setVisible(hit);shown+=hit
        self.column.arrange();return shown


class MenuItem(QAbstractButton):
    def __init__(self,title,parent):
        super().__init__(parent);self.title=title;self.setCheckable(True);self.setAutoExclusive(True);self.setAccessibleName(title);self.over=0.0;self.found=True
        self.setCursor(Qt.CursorShape.PointingHandCursor);self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed);self.glow=animation(self,140,self.lit);self.narrow=False
    def lit(self,k):self.over=float(k);self.update()
    def aim(self,on):
        self.glow.stop()
        if still():return self.lit(1.0 if on else 0.0)
        self.glow.setStartValue(self.over);self.glow.setEndValue(1.0 if on else 0.0);self.glow.start()
    def enterEvent(self,event):self.aim(True);super().enterEvent(event)
    def leaveEvent(self,event):self.aim(False);super().leaveEvent(event)
    def sizeHint(self):line=self.fontMetrics().height();return QSize(line*3 if self.narrow else line*3+self.fontMetrics().horizontalAdvance(self.title)+14,round(line*1.75))
    def minimumSizeHint(self):return self.sizeHint()
    def paintEvent(self,_):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);box=QRectF(self.rect()).adjusted(1,1,-1,-1);glow=QColor(COLORS['accent'])
        glow.setAlpha(int(18*self.over));p.setPen(Qt.PenStyle.NoPen);p.setBrush(glow);p.drawRoundedRect(box,9,9)
        if self.hasFocus():p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(QColor(COLORS['focus']),1));p.drawRoundedRect(box,9,9)
        ink=QColor(COLORS['title'] if self.isChecked() else COLORS['text'] if self.over>0.5 else COLORS['muted']);mark=QColor(COLORS['accent']) if self.isChecked() else ink
        if not self.found:ink=mark=QColor(COLORS['border'])
        self.draw(p,ink,mark);p.end()
    def draw(self,p,ink,mark):
        side=self.fontMetrics().height()*0.95;x=(self.width()-side)/2 if self.narrow else 14
        draw_icon(p,self.title,QRectF(x,(self.height()-side)/2,side,side),mark)
        if not self.narrow:p.setPen(ink);p.setFont(self.font());p.drawText(QRectF(x+side+12,0,self.width()-x-side-14,self.height()),int(Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeft),self.title)


class RailItem(MenuItem):
    """A main page: the icon with its name in small letters under it."""
    def words(self):font=self.font();font.setPixelSize(max(11,round(self.fontInfo().pixelSize()*0.72)));return font
    def sizeHint(self):line=self.fontMetrics().height();return QSize(max(round(line*4.6),QFontMetrics(self.words()).horizontalAdvance(self.title)+14),round(line*2.55))
    def draw(self,p,ink,mark):
        side=self.fontMetrics().height()*1.0;top=self.height()*0.14;draw_icon(p,self.title,QRectF((self.width()-side)/2,top,side,side),mark)
        p.setPen(ink);p.setFont(self.words());p.drawText(QRectF(2,top+side+2,self.width()-4,self.height()-top-side-4),int(Qt.AlignmentFlag.AlignCenter),self.title)


class Menu(QWidget):
    """The side menu. A lilac plate glides to the picked page."""
    picked=Signal(int)
    def __init__(self,kind=MenuItem):
        super().__init__();self.kind=kind;self.items=[];self.plate=None;self.goal=None;self.anim=animation(self,220,self.move_plate)
        self.box=QVBoxLayout(self);self.box.setContentsMargins(0,0,0,0);self.box.setSpacing(3);self.box.addStretch(1)
    def move_plate(self,rect):self.plate=QRectF(rect);self.update()
    def add(self,title):
        item=self.kind(title,self);index=len(self.items);self.items.append(item);self.box.insertWidget(index,item);item.clicked.connect(lambda:self.picked.emit(index))
    def select(self,index):self.items[index].setChecked(True);self.follow(glide=True)
    def follow(self,glide=False):
        item=next((i for i in self.items if i.isChecked()),None);goal=QRectF(item.geometry()) if item else None
        if goal==self.goal:return
        self.goal=goal;self.anim.stop()
        if not glide or goal is None or self.plate is None or still() or not self.isVisible():self.plate=goal;self.update();return
        self.anim.setStartValue(self.plate);self.anim.setEndValue(goal);self.anim.start()
    def keyPressEvent(self,event):
        step={Qt.Key.Key_Down:1,Qt.Key.Key_Up:-1}.get(event.key());at=next((i for i,item in enumerate(self.items) if item.isChecked()),0)
        if step is None or not 0<=at+step<len(self.items):return super().keyPressEvent(event)
        self.items[at+step].setFocus();self.picked.emit(at+step)
    def paintEvent(self,_):
        if self.anim.state()!=self.anim.State.Running:self.follow()
        if self.plate is None:return
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);box=self.plate.adjusted(1,1,-1,-1);fill=QLinearGradient(box.topLeft(),box.topRight())
        fill.setColorAt(0,QColor(COLORS['selected']));fill.setColorAt(1,QColor(COLORS['plate']));p.setPen(Qt.PenStyle.NoPen);p.setBrush(fill);p.drawRoundedRect(box,9,9)
        p.setBrush(QColor(COLORS['accent']));p.drawRoundedRect(QRectF(box.left(),box.top()+box.height()*0.26,3,box.height()*0.48),1.5,1.5);p.end()


class Rail(QWidget):
    """The main menu down the left side of the window, in place of tabs along the top. `brand` sits above it."""
    def __init__(self,tabs,brand):
        super().__init__();self.setObjectName('rail');self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground);self.tabs=tabs
        self.column=QVBoxLayout(self);self.column.setContentsMargins(8,12,8,10);self.column.setSpacing(12);self.column.addWidget(brand,0,Qt.AlignmentFlag.AlignHCenter)
        self.menu=Menu(RailItem);self.area=QScrollArea();self.area.setWidgetResizable(True);self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.area.setWidget(self.menu)
        self.column.addWidget(self.area,1)
        for i in range(tabs.count()):self.menu.add(tabs.tabText(i))
        tabs.tabBar().hide();self.menu.select(tabs.currentIndex());self.menu.picked.connect(self.pick);tabs.currentChanged.connect(self.menu.select);self.fit()
    def pick(self,i):self.tabs.shown=self.tabs.currentWidget();self.tabs.setCurrentIndex(i);self.tabs.shown=None   # `shown` makes the page fade.
    def fit(self):self.setFixedWidth(max(112,max(item.sizeHint().width() for item in self.menu.items)+16+self.area.verticalScrollBar().sizeHint().width()*(self.area.verticalScrollBar().maximum()>0)))
    def resizeEvent(self,event):super().resizeEvent(event);self.fit()
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (event.Type.FontChange,event.Type.StyleChange) and hasattr(self,'area'):self.fit()


class SettingsPages(QWidget):
    """Side menu, search and pages. Has the parts of QTabWidget that the window and tests use."""
    currentChanged=Signal(int)
    def __init__(self):
        super().__init__();self.setObjectName('settingsPages');row=QHBoxLayout(self);row.setContentsMargins(0,0,0,0);row.setSpacing(0)
        self.side=QScrollArea();self.side.setObjectName('settingsSide');self.side.setWidgetResizable(True);self.side.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner=QWidget();inner.setObjectName('settingsSideInner');column=QVBoxLayout(inner);column.setContentsMargins(12,14,12,12);column.setSpacing(12)
        self.search=QLineEdit();self.search.setPlaceholderText('Find a setting');self.search.setAccessibleName('Find a setting');self.search.setClearButtonEnabled(True);column.addWidget(self.search)
        self.menu=Menu();column.addWidget(self.menu,1);self.side.setWidget(inner);row.addWidget(self.side)
        right=QVBoxLayout();right.setContentsMargins(0,0,0,0);right.setSpacing(0);row.addLayout(right,1)
        self.none=QLabel('No setting has those words. Try one shorter word.');self.none.setObjectName('quiet');self.none.setContentsMargins(24,16,24,0);self.none.hide();right.addWidget(self.none)
        self.stack=QStackedWidget();right.addWidget(self.stack,1);self.fade=Fade(self);self.titles=[];self.narrow=False
        self.side.verticalScrollBar().rangeChanged.connect(lambda *_:self.fit());self.menu.picked.connect(self.pick);self.search.textChanged.connect(self.find)
    def addPage(self,title,summary):
        page=SettingsPage(title,summary);self.titles.append(title);self.stack.addWidget(page);self.menu.add(title)
        if len(self.titles)==1:self.menu.select(0)
        self.fit();return page
    def count(self):return self.stack.count()
    def widget(self,i):return self.stack.widget(i)
    def currentIndex(self):return self.stack.currentIndex()
    def tabText(self,i):return self.titles[i]
    def setCurrentIndex(self,i):
        if not 0<=i<self.count():return
        self.menu.select(i)
        if i!=self.stack.currentIndex():self.stack.setCurrentIndex(i);self.currentChanged.emit(i)
    def pick(self,i):
        """The player picked a page: fade from the old one."""
        old=self.stack.currentWidget()
        if i!=self.stack.currentIndex() and not still() and self.isVisible():
            self.fade.start(old.grab(),QRect(self.stack.mapTo(self,self.stack.rect().topLeft()),self.stack.size()),COLORS['accent'])
        self.setCurrentIndex(i)
    def find(self,text):
        words=text.casefold().split();hits=[self.widget(i).filter(words) for i in range(self.count())]
        for item,n in zip(self.menu.items,hits):item.found=bool(n);item.update()
        self.none.setVisible(not any(hits));self.stack.setVisible(any(hits))
        if any(hits) and not hits[self.currentIndex()]:self.setCurrentIndex(next(i for i,n in enumerate(hits) if n))
        if words:self.stack.currentWidget().verticalScrollBar().setValue(0)
    def fit(self):
        """Icons only when the window is too narrow for the words."""
        line=self.fontMetrics().averageCharWidth();self.narrow=self.width()<line*85
        for item in self.menu.items:item.narrow=self.narrow;item.setToolTip(item.title if self.narrow else '');item.updateGeometry()
        if self.narrow and self.search.text():self.search.clear()   # Or the pages would stay filtered with no box to clear.
        self.search.setVisible(not self.narrow);widest=max((item.sizeHint().width() for item in self.menu.items),default=0)
        bar=self.side.verticalScrollBar();spare=bar.sizeHint().width()*(bar.maximum()>0)      # room for the scroll bar when the window is too low for all pages
        self.side.setFixedWidth(spare+(widest+26 if self.narrow else max(widest+44,line*24)))
    def resizeEvent(self,event):super().resizeEvent(event);self.fit()
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (event.Type.FontChange,event.Type.StyleChange) and hasattr(self,'narrow'):self.fit()


def style():
    c=COLORS
    return f"""
QWidget#settingsPages, QWidget#settingsCanvas, QWidget#cardColumn {{ background: transparent; }}
QWidget#rail {{ background: {c['side']}; border-right: 1px solid {c['side_edge']}; }}
QWidget#rail QWidget {{ background: transparent; }}
QTabWidget#mainTabs::pane {{ border: none; }}
QScrollArea#settingsPage, QScrollArea#settingsPage > QWidget {{ background: {c['background']}; }}
QScrollArea#settingsSide {{ background: {c['side']}; border-right: 1px solid {c['side_edge']}; }}
QWidget#settingsSideInner {{ background: {c['side']}; }}
QWidget#settingsSideInner QWidget {{ background: transparent; }}
QWidget#settingsSideInner QLineEdit {{ background: {c['field']}; padding: 7px 9px; border-radius: 8px; }}
QLabel#pageTitle {{ color: {c['title']}; font-size: 27px; font-weight: bold; }}
QPlainTextEdit {{ background: {c['chat']}; border: 1px solid {c['side_edge']}; border-radius: 10px; }}
QFrame#card {{ background: {c['surface']}; border: 1px solid {c['edge']}; border-radius: 12px; }}
QWidget#cardBody, QWidget#cardButtons {{ background: transparent; }}
QFrame#card QLabel#sectionHeading {{ color: {c['heading']}; background: transparent; border: none; border-bottom: 1px solid {c['edge']}; border-radius: 0; padding: 13px 14px; margin: 0; }}
QFrame#card QLabel#cardNote {{ color: {c['muted']}; }}
QFrame#card QLineEdit, QFrame#card QComboBox, QFrame#card QSpinBox {{ background: {c['inset']}; border-radius: 8px; padding: 8px 10px; }}
QFrame#card QPlainTextEdit, QFrame#card QListWidget {{ background: {c['inset']}; border: 1px solid {c['border']}; border-radius: 8px; }}
QFrame#card QPlainTextEdit:focus, QFrame#card QListWidget:focus {{ border: 1px solid {c['focus']}; }}
QListWidget#crewList::item {{ border-radius: 7px; padding: 4px 6px; }}
QListWidget#crewList::item:selected {{ background: {c['selected']}; color: {c['title']}; }}
QFrame#card QPushButton {{ border-radius: 8px; padding: 8px 15px; }}
QFrame#card QPushButton[chip="true"] {{ background: {c['selected']}; border-radius: 13px; padding: 4px 11px; }}
QFrame#card QPushButton[chip="true"]:hover {{ border: 1px solid {c['accent']}; }}
QWidget#fold {{ background: {c['inset']}; border: 1px solid {c['edge']}; border-radius: 8px; }}
QToolButton#foldHead {{ background: {c['inset']}; color: {c['text']}; border: 1px solid {c['edge']}; border-radius: 8px; padding: 8px 10px; text-align: left; }}
QToolButton#moreHead {{ background: transparent; color: {c['muted']}; border: 1px solid transparent; border-radius: 8px; padding: 5px 8px 5px 0; }}
QToolButton#moreHead:hover, QToolButton#moreHead:focus {{ color: {c['text']}; border: 1px solid {c['focus']}; }}
QFrame#moreBody {{ background: transparent; border: none; }}
QToolButton#foldHead:hover, QToolButton#foldHead:focus {{ border: 1px solid {c['focus']}; }}
QLabel#foldBody {{ color: {c['muted']}; padding: 10px 14px; }}
QSlider {{ background: transparent; min-height: 26px; }}
QSlider::groove:horizontal {{ height: 6px; background: {c['border']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {c['focus']}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {c['knob']}; width: 18px; height: 18px; margin: -6px 0; border-radius: 9px; border: 1px solid {c['focus']}; }}
QSlider::handle:horizontal:focus {{ border: 3px solid {c['accent']}; }}
QPushButton#socket {{ background: {c['inset']}; border: 1px solid {c['edge']}; border-radius: 10px; padding: 8px 10px; text-align: left; }}
QPushButton#socket[filled="true"] {{ border: 1px solid {c['border']}; border-left: 3px solid {c['accent']}; }}
QPushButton#socket:hover {{ background: {c['hover']}; }}
QPushButton#socket:checked {{ background: {c['selected']}; border: 1px solid {c['focus']}; color: {c['title']}; }}
QPushButton#socket:focus {{ border: 1px solid {c['focus']}; }}
QWidget#chatTools {{ background: {c['button']}; border: 1px solid {c['border']}; border-radius: 9px; }}
QWidget#chatTools QPushButton {{ background: transparent; border: none; padding: 4px 9px; }}
QWidget#chatTools QPushButton:hover {{ background: {c['hover']}; }}
"""
