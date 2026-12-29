"""Local charts. Never mix coordinates or distances between systems."""
import math
from PySide6.QtCore import Qt,Signal,QPointF,QRectF
from PySide6.QtGui import QColor,QPen
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QPushButton,QHBoxLayout,QCompleter
from . import hud
from .atlas_points import POINTS
from .hud_qt import Chart
from .wheel_guard import PageComboBox

def reference(system):
    if system=='Stanton':
        return hud.SPACE,hud.PLANETS,()
    space={};planets={};belts=[];moons=[]
    for name,kind,x,y,z,inner,outer in POINTS[system]:
        if kind=='belt':
            belts.append((name,x,y,inner,outer))
            continue
        if kind=='star':continue
        space[name]=(x,y,z,0)
        if kind=='planet':planets[name]=()
        if kind=='moon':moons.append(name)
    if moons:planets['Pyro V']=tuple(moons)
    return space,planets,belts

class DistanceChart(Chart):
    selectedPoint=Signal(str,bool)
    pair=()
    def set_system(self,system):
        self.locations,self.planets,self.belts=reference(system)
        self.offset=QPointF();self.zoom=1.;self.focus='system';self.anchors={}
        self.update()
    def __init__(self):
        super().__init__()
        self.offset=QPointF();self.anchors={};self.drag=None
    def mousePressEvent(self,event):
        self.drag=event.position(),self.offset
    def mouseMoveEvent(self,event):
        if self.drag:
            self.offset=self.drag[1]+(event.position()-self.drag[0]);self.update()
    def mouseReleaseEvent(self,event):
        if self.drag and (event.position()-self.drag[0]).manhattanLength()<6 and self.anchors:
            candidates=[n for n in self.anchors if n in self.planets and (self.anchors[n]-event.position()).manhattanLength()<11]
            nearest=min(candidates or self.anchors,key=lambda n:(self.anchors[n]-event.position()).manhattanLength())
            if (self.anchors[nearest]-event.position()).manhattanLength()<24:
                self.selectedPoint.emit(nearest,event.button()==Qt.RightButton)
        self.drag=None
    def wheelEvent(self,event):
        old=self.zoom;super().wheelEvent(event)
        cursor=event.position()-QPointF(self.width()/2,self.height()/2)
        self.offset=cursor-(cursor-self.offset)*(self.zoom/old)
    def space(self,p,u,values):
        if self.focus=='system':
            centre=(0,0);reach=max(math.hypot(*v[:2]) for v in self.locations.values())*1.05;names=list(self.locations)
        else:
            centre=self.locations[self.focus][:2];names=[self.focus,*self.planets[self.focus]]
            reach=max(math.dist(centre,self.locations[m][:2]) for m in self.planets[self.focus])*1.35
        scale=min(self.width(),self.height())*.45/reach*self.zoom
        origin=QPointF(self.width()/2,self.height()/2)+self.offset
        def project(x,y,z,*_):return origin+QPointF((x-centre[0])*scale,(centre[1]-y)*scale)
        self.anchors={n:project(*self.locations[n]) for n in names}
        p.setBrush(Qt.NoBrush);p.setPen(QPen(QColor('#223448'),1))
        if self.focus=='system':
            for name,x,y,inner,outer in self.belts:
                centre_pt=project(x,y,0)
                for radius in (inner,outer):
                    p.drawEllipse(centre_pt,radius*scale,radius*scale)
                if outer*scale>35:
                    p.save();p.setPen(QColor('#9daec9'));p.drawText(centre_pt+QPointF(inner*scale,0),name);p.restore()
        for name in (self.planets if self.focus=='system' else self.planets[self.focus]):
            rad=math.dist(centre,self.locations[name][:2])*scale;p.drawEllipse(origin,rad,rad)
        if self.focus=='system':
            p.setPen(Qt.NoPen)
            for radius in range(32,0,-1):
                p.setBrush(QColor(255,197,106,15 if radius>8 else 100));p.drawEllipse(origin,radius,radius)
        if len(self.pair)==2:
            p.setPen(QPen(QColor('#c8abff'),1.6,Qt.DashLine));p.drawLine(*(project(*pos) for pos in self.pair))
        occupied=[]
        for n,pt in sorted(self.anchors.items(),key=lambda e:e[0] in self.planets):
            planet=n in self.planets
            p.setPen(QPen(QColor('#7cd7ff'),1));p.setBrush(QColor('#244c65'))
            r=9 if planet else (4 if self.focus!='system' or self.zoom>5 else 2)
            p.drawEllipse(pt,r,r)
        for n in sorted(names,key=lambda n:(self.locations[n][:3] not in self.pair,n not in self.planets)):
            pt=self.anchors[n];pos=self.locations[n][:3]
            selected=pos in self.pair
            if selected:
                col=QColor('#64fad6' if self.pair[0]==pos else '#f4b27a')
                p.setBrush(Qt.NoBrush);p.setPen(QPen(col,2));p.drawEllipse(pt,14,14)
            if selected or n in self.planets or self.focus!='system' or self.zoom>3 or 'Jump Point' in n or n=='Levski':
                p.setPen(col if selected else QColor('#ddedff'))
                width=p.fontMetrics().horizontalAdvance(n)+16
                for delta in (16,-42,41,-67):
                    box=QRectF(pt.x()-width/2,pt.y()+delta,width,24)
                    if not any(box.intersects(old) for old in occupied):
                        p.fillRect(box,QColor('#101926'));p.drawText(box,Qt.AlignCenter,n);occupied.append(box);break
        p.setPen(QColor('#9aabc6'));p.drawText(18,self.height()-18,'Right-click origin   /   Click destination   /   Drag to pan   /   Wheel to zoom')

class Atlas(QWidget):
    def __init__(self):
        super().__init__()
        col=QVBoxLayout(self)
        self.chart=DistanceChart()
        self.system=PageComboBox();self.system.addItems(['Stanton','Pyro','Nyx'])
        self.focus=PageComboBox()
        self.a=PageComboBox();self.z=PageComboBox()
        self.info=QLabel()
        self.info.setMinimumWidth(114)
        reset=QPushButton('Reset view');reset.clicked.connect(self.reset)
        for box in (self.a,self.z):
            box.setMinimumContentsLength(12)
            box.setSizeAdjustPolicy(box.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setEditable(True);box.setInsertPolicy(box.InsertPolicy.NoInsert)
            box.completer().setCompletionMode(QCompleter.PopupCompletion)
            box.completer().setFilterMode(Qt.MatchContains)
            box.currentTextChanged.connect(self.calc)
        for items in [(QLabel('System'),self.system,self.focus,reset),(QLabel('From'),self.a,QLabel('To'),self.z,self.info)]:
            line=QHBoxLayout()
            for w in items:line.addWidget(w,int(isinstance(w,PageComboBox)))
            col.addLayout(line)
        col.addWidget(self.chart,1)
        note=QLabel('Reference coordinates only. Straight-line distance, not a flight path or live fix. Some bodies and stations may be absent or outdated.')
        note.setWordWrap(True);col.addWidget(note)
        self.chart.selectedPoint.connect(lambda name,start:(self.a if start else self.z).setCurrentText(name))
        self.system.currentTextChanged.connect(self.change)
        self.focus.currentIndexChanged.connect(self.reset)
        self.change('Stanton')

    def change(self,system):
        self.chart.set_system(system)
        for box in (self.a,self.z,self.focus):
            box.blockSignals(True);box.clear()
        self.focus.addItem('Full system')
        self.focus.addItems([n for n,moons in self.chart.planets.items() if moons])
        self.focus.setEnabled(self.focus.count()>1)
        for box in (self.a,self.z):box.addItems(sorted(self.chart.locations,key=str.casefold))
        a,z={'Stanton':('Hurston','microTech'),'Pyro':('Bloom','Terminus'),'Nyx':('Levski','Nyx I')}[system]
        self.a.setCurrentText(a);self.z.setCurrentText(z)
        for box in (self.a,self.z,self.focus):box.blockSignals(False)
        self.reset();self.calc()

    def reset(self,*_):
        self.chart.focus=self.focus.currentText() if self.focus.currentIndex()>0 else 'system'
        self.chart.zoom=1.;self.chart.offset=QPointF();self.chart.anchors={}
        self.chart.update()

    def calc(self,*_):
        locations=[self.chart.locations.get(box.currentText()) for box in (self.a,self.z)]
        self.chart.pair=tuple(loc[:3] for loc in locations) if all(locations) else ()
        self.info.setText(f'{math.dist(*self.chart.pair)/1000:,.0f} km' if self.chart.pair else 'Choose two points')
        self.chart.update()
