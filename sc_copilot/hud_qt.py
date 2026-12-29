"""The HUD window (owner request 2026-12-27): On foot, Flight and Map pages for a second monitor, with a missile warning across any of
them. All art is Nexus's own, drawn from simple shapes. Logic is in hud.py; readings are the live displays' (official telemetry and the
game log). It only shows things: no key presses and no game actions."""
import math
import time

from PySide6.QtCore import QPointF,QRectF,Qt
from PySide6.QtGui import QColor,QGuiApplication,QKeySequence,QPainter,QPen,QPixmap,QShortcut
from PySide6.QtWidgets import QButtonGroup,QCheckBox,QComboBox,QHBoxLayout,QLabel,QLineEdit,QListWidget,QPushButton,QStackedWidget,QVBoxLayout,QWidget

from . import hud,missions_log
from .flight_fields import ANNUNCIATORS
from .live_displays import OPERATOR_MODES,distance_text,eta_text,pct,quantum_phase,shield_faces
from .live_displays_qt import BodyView,fall_color
from .motion_qt import ticker
from .paint_qt import CENTER,COLORS,Display,LEFT,NO_BRUSH,NO_PEN,RIGHT,SEV_COLOR,arc,bar,color,draw_ship,halo,text

LINE='#6fd6e8'       # the HUD's own rim colour, the same in every theme
INK='#e8f6fa'
DIM='#7b8d96'
FRAME_MS=50


class Board(Display):
    """One HUD page: black ground, bracketed panels and the missile warning."""
    def __init__(self,parent=None,*,clock=time.time):
        super().__init__(parent);self.clock=clock;self.setMinimumSize(720,400)

    def unit(self):return max(11.0,min(26.0,self.width()/80,self.height()/36))

    def background(self):
        ratio=self.devicePixelRatioF();key=(self.width(),self.height(),ratio)
        if self.backdrop is None or self.backdrop[0]!=key:
            picture=QPixmap(max(1,round(self.width()*ratio)),max(1,round(self.height()*ratio)));picture.setDevicePixelRatio(ratio);picture.fill(QColor('#000000'))
            p=QPainter(picture);p.setPen(QPen(color(LINE,22),1))
            for x in range(20,self.width(),40):
                for y in range(20,self.height(),40):p.drawPoint(x,y)
            p.end();self.backdrop=(key,picture)
        return self.backdrop[1]

    def panel(self,p,box,title,u):
        """A thin frame with bright corners and a small header. Returns the room inside."""
        p.setBrush(color(LINE,10));p.setPen(QPen(color(LINE,55),1));p.drawRect(box);k=u*0.9;p.setPen(QPen(QColor(LINE),2))
        for x,dx in ((box.left(),1),(box.right(),-1)):
            for y,dy in ((box.top(),1),(box.bottom(),-1)):p.drawPolyline([QPointF(x+dx*k,y),QPointF(x,y),QPointF(x,y+dy*k)])
        text(p,QRectF(box.x()+u*0.7,box.y()+u*0.3,box.width()-u*1.4,u*1.2),title.upper(),u*0.8,LINE,LEFT,True)
        return box.adjusted(u*0.7,u*1.8,-u*0.7,-u*0.5)

    def rows(self,p,box,u,pairs,size=1.0):
        """Label on the left, value on the right, as many as fit."""
        y=box.y();tall=u*1.6*size
        for label,value,*rest in pairs:
            if y+tall>box.bottom()+1:break
            text(p,QRectF(box.x(),y,box.width()*0.45,tall),label,u*0.85*size,DIM,LEFT)
            text(p,QRectF(box.x()+box.width()*0.4,y,box.width()*0.6,tall),value,u*1.05*size,rest[0] if rest else INK,RIGHT,True);y+=tall

    def gauges(self,p,box,u,items):
        y=box.y()
        for label,value,col in items:
            if y+u*2.3>box.bottom()+1:break
            text(p,QRectF(box.x(),y,box.width(),u*1.2),label,u*0.85,DIM,LEFT)
            text(p,QRectF(box.x(),y,box.width(),u*1.2),'—' if value is None else f'{value:.0f}%',u*1.05,INK,RIGHT,True)
            bar(p,QRectF(box.x(),y+u*1.35,box.width(),u*0.45),None if value is None else value/100,col or fall_color(value or 0).name(),track='#10181b');y+=u*2.3

    def draw(self,p):
        u=self.unit()
        if self.view is None or not self.view.fresh:return self.waiting(p,'Waiting for game telemetry…\nConnect it in Operations.')
        self.page(p,self.view,self.view.values,u);self.warning(p,self.view.values,u)

    def warning(self,p,values,u):
        level=hud.missile(values)
        if level is None:return
        w,h=self.width(),self.height();beat=1.0 if self.still else 0.5+0.5*math.sin(self.t*12);red=SEV_COLOR['critical']
        p.setBrush(NO_BRUSH);p.setPen(QPen(color(red,120+135*beat),u*0.8));p.drawRect(QRectF(u*0.4,u*0.4,w-u*0.8,h-u*0.8))
        band=QRectF(w*0.18,h*0.1,w*0.64,u*6);p.setBrush(color('#2a0508',235));p.setPen(QPen(color(red,200+55*beat),2));p.drawRect(band)
        text(p,QRectF(band.x(),band.y()+u*0.3,band.width(),u*3.6),'MISSILE WARNING',u*3.2,color(red,190+65*beat).name(),CENTER,True)
        counters='  ·  '.join(f'{label} {values[key]}' for key,label in (('decoy_amount','DECOYS'),('noise_amount','NOISE')) if key in values)
        text(p,QRectF(band.x(),band.y()+u*3.9,band.width(),u*1.6),counters or 'Countermeasures not reported',u*1.2,INK,CENTER,True)

    def page(self,p,v,values,u):raise NotImplementedError


class FootPage(Board):
    """Your suit as a wire figure, with vitals, injuries, where you are and your contracts."""
    LIMBS=BodyView.LIMBS;figure=BodyView.figure;turned=staticmethod(BodyView.turned)

    def __init__(self,parent=None,*,data=None,**kw):
        super().__init__(parent,**kw);self.data=data;self.saved=();self.read_at=-math.inf;self.outline=(None,None)

    def set_view(self,view,t):
        if self.data is not None and not 0<=t-self.read_at<5:
            self.read_at=t
            try:self.saved=missions_log.load(missions_log.path(self.data))
            except OSError:self.saved=()
        super().set_view(view,t)

    def page(self,p,v,values,u):
        w,h=self.width(),self.height();gap=u*0.7;side=w*0.27;tall=h-gap*2
        inside=self.panel(p,QRectF(gap,gap,side,tall*0.52),'Vitals',u)
        self.gauges(p,inside,u,[(label,pct(values,key),None) for key,label in (('health','Health'),('oxygen','Oxygen'),('hunger','Food'),('thirst','Water'))])
        air=[]
        for key,label,fmt in (('actor_heart_rate_raw','Heart','{:.0f} bpm'),('actor_body_temperature_current','Body temperature','{:.1f} °C'),
                              ('environment_temperature_raw','Outside','{:.0f} °C'),('actor_gravity_raw','Gravity','{:.2f} g'),('actor_pressure_raw','Pressure','{:.2f} atm')):
            if isinstance(values.get(key),(int,float)):air.append((label,fmt.format(values[key])))
        if 'environment_breathable' in values:air.append(('Air','Breathable',SEV_COLOR['ok']) if values['environment_breathable'] else ('Air','Not breathable',SEV_COLOR['minor']))
        self.rows(p,self.panel(p,QRectF(gap,gap*2+tall*0.52,side,tall*0.48-gap),'Suit and surroundings',u),u,air)
        mid=QRectF(side+gap*2,gap,w-side*2-gap*4,tall);self.suit(p,mid,v,values,u)
        x=w-side-gap;part=(tall-gap*2)/3;names=values.get('location_names') or ()
        conds=v.conditions
        self.rows(p,self.panel(p,QRectF(x,gap,side,part),'Injuries and warnings',u),u,
                  [(c.label,c.detail,SEV_COLOR[c.severity]) for c in conds] or [('All clear','',SEV_COLOR['ok'])])
        here=[('Near' if i==0 else '',name) for i,name in enumerate(reversed(names[-3:]))]
        if values.get('jurisdiction'):here.append(('Law',values['jurisdiction']))
        if 'armistice_zone' in values:here.append(('Armistice','Inside' if values['armistice_zone'] else 'Outside',SEV_COLOR['ok' if values['armistice_zone'] else 'minor']))
        if values.get('crime_stat'):here.append(('CrimeStat',str(values['crime_stat']),SEV_COLOR['critical']))
        if values.get('actor_uec_balance'):here.append(('aUEC',f'{values["actor_uec_balance"]:,}'))
        self.rows(p,self.panel(p,QRectF(x,gap*2+part,side,part),'Location',u),u,here)
        box=self.panel(p,QRectF(x,gap*3+part*2,side,part),'Contracts',u);y=box.y()
        for title,detail in hud.contracts(values,self.saved,self.clock()) or [('None open','')]:
            if y+u*2.6>box.bottom()+1:break
            text(p,QRectF(box.x(),y,box.width(),u*1.4),title,u*1.0,INK,LEFT,True);text(p,QRectF(box.x(),y+u*1.35,box.width(),u*1.1),detail,u*0.8,DIM,LEFT);y+=u*2.7

    def suit(self,p,box,v,values,u):
        s=min(box.width()*0.5,box.height()*0.46);cx,cy=box.center().x(),box.center().y();health=pct(values,'health')
        tint=QColor(DIM) if v.life=='dead' else QColor(LINE) if health is None or health>=75 else fall_color(health,75,50,25)
        halo(p,cx,cy,s*0.8,s,tint,34)
        for i,k in enumerate((0.55,0.72)):   # the floor rings under the figure
            p.setBrush(NO_BRUSH);p.setPen(QPen(color(tint.name(),110-45*i),1.2));p.drawEllipse(QPointF(cx,cy+s*0.93),s*k,s*k*0.16)
        key=round(s,1)
        if self.outline[0]!=key:self.outline=(key,self.figure(s))
        body=self.outline[1];p.save();p.translate(cx,cy)
        p.setBrush(color(tint.name(),26));p.setPen(QPen(tint,1.6));p.drawPath(body);p.setClipPath(body);p.setPen(QPen(color(tint.name(),60),1))
        for i in range(-20,20):p.drawLine(QPointF(-s,i*s/18),QPointF(s,i*s/18))
        if not self.still:
            y=(-1+2*((self.t*0.3)%1))*s;p.setPen(QPen(color(INK,150),2));p.drawLine(QPointF(-s,y),QPointF(s,y))
        p.setClipping(False)
        for part,severity,_ in v.injuries:
            if part in BodyView.AREAS:
                ax,ay=BodyView.AREAS[part];halo(p,ax*s,ay*s,.16*s,.16*s,SEV_COLOR['critical' if severity=='severe' else 'serious'],190)
        p.restore()
        posture='DOWNED' if v.life=='downed' else 'DEAD' if v.life=='dead' else {'on_foot':'ON FOOT','eva':'EVA'}.get(v.activity,'SEATED' if values.get('actor_locomotion','').endswith('SEATED') else '')
        text(p,QRectF(box.x(),box.y(),box.width(),u*2),posture,u*1.4,tint.name(),CENTER,True)


class FlightPage(Board):
    """Your ship with its shield sides, flight figures, quantum drive, countermeasures and system lights."""
    def __init__(self,parent=None,*,hologram=None,**kw):
        super().__init__(parent,**kw)
        if hologram is None:
            from .core import DATA
            from .ship_hologram_qt import Hologram
            hologram=Hologram(DATA)
        self.hologram=hologram

    def page(self,p,v,values,u):
        w,h=self.width(),self.height();gap=u*0.7;side=w*0.25;tall=h-gap*2
        if not any(k in values for k in ('ship_class','heading_raw','speed_raw','hull_pct')):
            return self.waiting(p,'Not in a vehicle\nThe On foot page shows you.')
        flight=[]
        for key,label,fmt in (('speed_raw','Speed','{:,.0f} m/s'),('altitude_raw','Altitude','{:,.0f} m'),('vertical_speed_indicator_raw','Climb or sink','{:+,.0f} m/s'),('heading_raw','Heading','{:03.0f}°')):
            if isinstance(values.get(key),(int,float)):flight.append((label,fmt.format(values[key])))
        mode=str(values.get('master_mode','')).replace('VEHICLE_MASTER_MODE_','')
        if mode:flight.append(('Mode','NAV' if mode=='NAVIGATION' else mode))
        if values.get('operator_mode') in OPERATOR_MODES.values():flight.append(('Seat',values['operator_mode'].replace('_',' ').title()))
        self.rows(p,self.panel(p,QRectF(gap,gap,side,tall*0.55),'Flight',u),u,flight,1.15)
        self.gauges(p,self.panel(p,QRectF(gap,gap*2+tall*0.55,side,tall*0.45-gap),'Fuel',u),u,
                    [(label,values.get(key),'#8fc7ff' if key!='quantum_fuel_pct' else '#b59bff') for key,label in (('hydrogen_fuel_pct','Hydrogen'),('quantum_fuel_pct','Quantum'))])
        self.ship(p,QRectF(side+gap*2,gap,w-side*2-gap*4,tall),v,values,u)
        x=w-side-gap;quantum=tall*0.36;counter=tall*0.2
        phase=quantum_phase(values);jump=[('Drive',(phase or 'not reported').title())]
        if values.get('qt_destination'):jump.append(('To',values['qt_destination']))
        if phase=='traveling':jump+=[('Arrive in',eta_text(values.get('qt_eta_s'))),('Distance left',distance_text(values.get('qt_remaining_km')))]
        elif phase in ('spooling','calibrating'):jump+=[('Spool',f'{values.get("qt_spool_pct",0):.0f}%'),('Calibration',f'{values.get("qt_calibration_pct",0):.0f}%')]
        self.rows(p,self.panel(p,QRectF(x,gap,side,quantum),'Quantum jump',u),u,jump,1.1)
        self.rows(p,self.panel(p,QRectF(x,gap*2+quantum,side,counter),'Countermeasures',u),u,
                  [(label,str(values.get(key,'—'))) for key,label in (('decoy_amount','Decoys'),('noise_amount','Noise'))],1.2)
        self.lights(p,self.panel(p,QRectF(x,gap*3+quantum+counter,side,tall-quantum-counter-gap*2),'Systems',u),values,u)

    def lights(self,p,box,values,u):
        names=list(ANNUNCIATORS.values());cw,ch=box.width()/2,box.height()/((len(names)+1)//2)
        for i,name in enumerate(names):
            state=str(values.get('warning_'+name,''));cell=QRectF(box.x()+(i%2)*cw+2,box.y()+(i//2)*ch+2,cw-4,ch-4)
            col=SEV_COLOR['critical'] if '_MAJOR_' in state else SEV_COLOR['minor'] if '_MINOR_' in state else LINE if state.endswith('NOMINAL') else DIM
            loud=col in (SEV_COLOR['critical'],SEV_COLOR['minor']);flash=state.endswith('FLASHING') and not self.still and int(self.t*4)%2
            p.setBrush(color(col,20 if flash else 70 if loud else 14));p.setPen(QPen(color(col,230 if loud else 90),1));p.drawRect(cell)
            label=name.replace('_',' ').upper()+(' OFF' if state.endswith('_OFF') else '')
            text(p,cell.adjusted(4,0,-4,0),label,u*0.85,INK if loud else col,CENTER,loud)

    def ship(self,p,box,v,values,u):
        cx,cy=box.center().x(),box.center().y();r=min(box.width(),box.height()-u*9)*0.4;faces=shield_faces(values)
        spans={4:((45,90),(225,90),(135,90),(-45,90)),2:((0,180),(180,180)),1:((0,360),)}.get(len(faces),())
        for k in (1.0,0.66,0.33):p.setBrush(NO_BRUSH);p.setPen(QPen(color(LINE,28),1));p.drawEllipse(QPointF(cx,cy),r*k*1.16,r*k*1.16)
        for value,(start,span) in zip(faces,spans):
            col=fall_color(value);gap=0 if span==360 else 5;arc(p,cx,cy,r,start+gap,span-2*gap,color(col.name(),40),r*0.07,False)
            full=(span-2*gap)*max(0,min(100,value))/100
            if full>0.5:arc(p,cx,cy,r,start+span/2-full/2,full,col,r*0.07)
            mid=math.radians(start+span/2) if span!=360 else math.radians(90)
            text(p,QRectF(cx+math.cos(mid)*r*1.2-u*2,cy-math.sin(mid)*r*1.2-u*0.7,u*4,u*1.4),f'{value:.0f}%',u,col.name(),CENTER,True)
        rim=QColor(SEV_COLOR['critical'] if any(k in str(values.get('warning_hit')) for k in ('_MAJOR_','_MINOR_')) else LINE)
        side=r*1.7;solid=self.hologram.ready(values.get('ship_class')) and self.hologram.draw(p,QRectF(cx-side/2,cy-side/2,side,side),self.now,0,0,rim) is not None
        if solid and (getattr(self.hologram,'shown',None) or {}).get('schematic'):
            text(p,QRectF(box.x(),box.y()+2*u,box.width(),u*1.4),'SCHEMATIC',u,DIM,CENTER)
        if not solid:draw_ship(p,self.kind(values),cx,cy,r*0.62,1.0,1.0,rim,t=self.t)
        text(p,QRectF(box.x(),box.y(),box.width(),u*2),(v.ship or 'Ship').replace('_',' '),u*1.4,INK,CENTER,True)
        hull=values.get('hull_pct');col=DIM if hull is None else fall_color(hull).name()
        text(p,QRectF(box.x(),box.bottom()-u*3.2,box.width(),u*1.6),'HULL —' if hull is None else f'HULL {hull:.0f}%',u*1.4,col,CENTER,True)
        bar(p,QRectF(cx-box.width()*0.3,box.bottom()-u*1.2,box.width()*0.6,u*0.55),None if hull is None else hull/100,col,track='#10181b')


class Chart(Board):
    """Stanton from above, one planet with its moons, or the ground around your last read position."""
    def __init__(self,parent=None,**kw):
        super().__init__(parent,**kw);self.setMinimumSize(420,320);self.focus='system';self.zoom=1.0;self.here=None;self.markers=[];self.selected=None

    def wheelEvent(self,event):
        self.zoom=max(0.5,min(40.0,self.zoom*(1.2 if event.angleDelta().y()>0 else 1/1.2)));self.update();event.accept()

    def draw(self,p):   # the map works with telemetry off
        u=self.unit();values=self.view.values if self.view else {}
        if self.focus=='ground':self.ground(p,u)
        else:self.space(p,u,values)
        self.warning(p,values,u)

    def space(self,p,u,values):
        w,h=self.width(),self.height();now=self.clock()
        if self.focus=='system':centre=(0.0,0.0);reach=4.6e10;names=list(hud.SPACE)
        else:
            centre=hud.SPACE[self.focus][:2];moons=hud.PLANETS[self.focus];names=[self.focus,*moons]
            reach=max(math.dist(centre,hud.SPACE[m][:2]) for m in moons)*1.35
        scale=min(w,h)*0.47/reach*self.zoom
        at=lambda pos:QPointF(w/2+(pos[0]-centre[0])*scale,h/2-(pos[1]-centre[1])*scale)
        if self.focus=='system':
            halo(p,w/2,h/2,u*1.4,u*1.4,'#ffe2a3',230)
            for planet in hud.PLANETS:
                r=math.hypot(*hud.SPACE[planet][:2])*scale;p.setBrush(NO_BRUSH);p.setPen(QPen(color(LINE,30),1));p.drawEllipse(QPointF(w/2,h/2),r,r)
        here=hud.named(values.get('location_names'));goal=hud.named((values.get('qt_destination'),))
        for name in names:
            x,y,z,radius=hud.SPACE[name];point=at((x,y));planet=name in hud.PLANETS
            if not radius:
                p.setPen(QPen(color(LINE,110),1));p.setBrush(NO_BRUSH);p.drawRect(QRectF(point.x()-3,point.y()-3,6,6))
            else:
                size=max(u*0.55 if planet else u*0.25,radius*scale);p.setBrush(color(LINE,60 if planet else 40));p.setPen(QPen(QColor(LINE),1.4));p.drawEllipse(point,size,size)
            if name in (here,goal):
                p.setBrush(NO_BRUSH);p.setPen(QPen(QColor(SEV_COLOR['ok' if name==here else 'minor']),2));p.drawEllipse(point,u*1.1,u*1.1)
            if planet or self.focus!='system' or self.zoom>6 or name in (here,goal):
                label=name+(' · you' if name==here else ' · quantum target' if name==goal else '')
                text(p,QRectF(point.x()-u*7,point.y()+u*0.8,u*14,u*1.2),label,u*(0.9 if planet else 0.75),INK if planet else DIM,CENTER,planet)
        for marker in self.markers:
            pos=hud.place(marker,now)
            if self.focus=='system' or math.dist(pos[:2],centre)<=reach:self.pin(p,at(pos[:2]),marker['name'] if marker['name']==self.selected else '',u,marker['name']==self.selected)
        if self.here is not None:self.me(p,at(hud.place(self.here,now)[:2]),u)
        text(p,QRectF(u,h-u*1.6,w-u*2,u*1.3),'Wheel zooms. Stanton only; ringed: where telemetry says you are, and your quantum target.',u*0.75,DIM,LEFT)

    def ground(self,p,u):
        w,h=self.width(),self.height()
        if self.here is None or not self.here['body']:
            return self.waiting(p,'No position on a planet or moon yet\nType /showlocation in the game chat, then press Read my position.')
        cx,cy=w/2,h/2;r=min(w,h)*0.42;now=self.clock()
        spots=[(m,*hud.course(self.here,m,now)) for m in self.markers if m['body']==self.here['body']]
        reach=max([1000.0,*(d for _,d,_ in spots)])*1.15/self.zoom
        for k in (1.0,0.66,0.33):
            p.setBrush(NO_BRUSH);p.setPen(QPen(color(LINE,45),1));p.drawEllipse(QPointF(cx,cy),r*k,r*k)
            text(p,QRectF(cx+4,cy-r*k,u*7,u),hud.far(reach*k),u*0.7,DIM,LEFT)
        text(p,QRectF(cx-u,cy-r-u*1.6,u*2,u*1.4),'N',u,LINE,CENTER,True)
        for marker,meters,bearing in spots:
            if meters<=reach:
                a=math.radians(bearing);self.pin(p,QPointF(cx+math.sin(a)*r*meters/reach,cy-math.cos(a)*r*meters/reach),f'{marker["name"]} · {hud.far(meters)}',u,marker['name']==self.selected)
        self.me(p,QPointF(cx,cy),u)
        text(p,QRectF(u,u*0.6,w-u*2,u*1.6),self.here['body'],u*1.3,INK,LEFT,True)

    def pin(self,p,point,label,u,selected):
        col=SEV_COLOR['minor'] if selected else '#c6b1e4';s=u*0.45
        p.setBrush(color(col,200));p.setPen(NO_PEN);p.drawPolygon([point,QPointF(point.x()-s,point.y()-s*2),QPointF(point.x(),point.y()-s*3),QPointF(point.x()+s,point.y()-s*2)])
        text(p,QRectF(point.x()+s*1.4,point.y()-s*3.2,u*14,u*1.2),label,u*0.8,col,LEFT,selected)

    def me(self,p,point,u):
        beat=0.0 if self.still else 0.5+0.5*math.sin(self.t*4)
        halo(p,point.x(),point.y(),u*(1+beat*0.5),u*(1+beat*0.5),SEV_COLOR['ok'],150);p.setBrush(QColor(SEV_COLOR['ok']));p.setPen(NO_PEN);p.drawEllipse(point,u*0.28,u*0.28)


class MapPage(QWidget):
    """The chart with the marker list beside it. The clipboard is read only when a button here is pressed."""
    def __init__(self,parent=None,*,data,clock=time.time,clipboard=None):
        super().__init__(parent);self.file=hud.path(data);self.clock=clock;self.clipboard=clipboard or (lambda:QGuiApplication.clipboard().text())
        from .wheel_guard import ClickTabWidget
        from .atlas_qt import Atlas
        tabs=ClickTabWidget();QVBoxLayout(self).addWidget(tabs)
        local=QWidget();tabs.addTab(local,'Stanton markers')
        self.atlas=Atlas();tabs.addTab(self.atlas,'Star map • Stanton / Pyro / Nyx')
        row=QHBoxLayout(local);row.setContentsMargins(0,0,0,0);self.chart=Chart(clock=clock);row.addWidget(self.chart,1);side=QVBoxLayout();row.addLayout(side)
        self.view=QComboBox();self.view.addItem('Stanton system','system')
        for planet in hud.PLANETS:self.view.addItem(planet+' and moons',planet)
        self.view.addItem('Around me (ground)','ground');self.view.currentIndexChanged.connect(self.look);side.addWidget(self.view)
        self.read_button=QPushButton('Read my position');self.read_button.clicked.connect(self.read_position);side.addWidget(self.read_button)
        self.name=QLineEdit();self.name.setPlaceholderText('Marker name');self.name.setMaxLength(40);side.addWidget(self.name)
        self.save_button=QPushButton('Mark this spot');self.save_button.clicked.connect(self.mark);side.addWidget(self.save_button)
        self.list=QListWidget();self.list.setMaximumWidth(330);self.list.currentRowChanged.connect(self.select);side.addWidget(self.list,1)
        self.remove_button=QPushButton('Remove marker');self.remove_button.clicked.connect(self.remove);side.addWidget(self.remove_button)
        self.note=QLabel('In the game chat type /showlocation, then press a button here. Markers on the ground can be off after a game patch.')
        self.note.setWordWrap(True);self.note.setMaximumWidth(330);side.addWidget(self.note)
        try:self.chart.markers=hud.load(self.file)
        except OSError:self.chart.markers=[];self.note.setText('Could not read your saved markers.')
        self.fill()

    def look(self,_=None):
        self.chart.focus=self.view.currentData();self.chart.zoom=1.0;self.chart.update()

    def fill(self):
        chosen=self.chart.selected;self.list.blockSignals(True);self.list.clear();now=self.clock()
        for marker in self.chart.markers:
            if self.chart.here is None:detail=marker['body'] or 'in space'
            else:
                meters,bearing=hud.course(self.chart.here,marker,now)
                detail=hud.far(meters)+('' if bearing is None else f', heading {bearing:03.0f}°')
            self.list.addItem(f'{marker["name"]}  ·  {detail}')
            if marker['name']==chosen:self.list.setCurrentRow(self.list.count()-1)
        self.list.blockSignals(False)

    def select(self,row):
        self.chart.selected=self.chart.markers[row]['name'] if 0<=row<len(self.chart.markers) else None;self.chart.update()

    def read_position(self):
        """The spot from the clipboard, or None with the reason shown."""
        pos=hud.parse(self.clipboard())
        if pos is None:
            self.note.setText('No position on the clipboard. Type /showlocation in the game chat, then press the button again.');return None
        self.chart.here=hud.spot(pos,self.clock());name,above=hud.nearest(pos)
        self.note.setText(f'You were {hud.far(above)} from {name}.' if above>1000 else f'You were on {name}.')
        self.fill();self.chart.update();return self.chart.here

    def mark(self):
        where=self.read_position()
        if where is None:return
        try:
            rows=hud.add(self.chart.markers,self.name.text(),where);hud.save(self.file,rows)
        except ValueError as exc:self.note.setText(str(exc));return
        except OSError:self.note.setText('Could not save the marker.');return
        self.chart.markers=rows;self.chart.selected=rows[-1]['name'];self.name.clear();self.fill();self.chart.update()

    def remove(self):
        row=self.list.currentRow()
        if not 0<=row<len(self.chart.markers):return
        rows=self.chart.markers[:row]+self.chart.markers[row+1:]
        try:hud.save(self.file,rows)
        except OSError:self.note.setText('Could not remove the marker.');return
        self.chart.markers=rows;self.chart.selected=None;self.fill();self.chart.update()


class HudWindow(QWidget):
    PAGES=(('foot','On foot'),('flight','Flight'),('map','Map'))

    def __init__(self,state,parent=None,*,data,clock=time.monotonic,still=None,hologram=None,clipboard=None):
        super().__init__(parent,Qt.WindowType.Window);self.setWindowTitle('Nexus · HUD');self.resize(1280,720)
        self.source=state;self.clock=clock;self.still=still or (lambda:False);self.scene=None;self.alarm=False
        self.setStyleSheet('HudWindow,QWidget#hudbar{background:#000000;} QLabel,QCheckBox{color:%s;} QPushButton:checked{color:#000000;background:%s;}'%(INK,LINE))
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout=QVBoxLayout(self);layout.setContentsMargins(6,6,6,6);bar_=QHBoxLayout();layout.addLayout(bar_);self.buttons=QButtonGroup(self);self.stack=QStackedWidget()
        self.pages={'foot':FootPage(data=data),'flight':FlightPage(hologram=hologram),'map':MapPage(data=data,clipboard=clipboard)}
        for i,(key,title) in enumerate(self.PAGES):
            button=QPushButton(title);button.setCheckable(True);self.buttons.addButton(button,i);bar_.addWidget(button);self.stack.addWidget(self.pages[key])
        self.buttons.idClicked.connect(lambda i:self.show_page(self.PAGES[i][0]));layout.addWidget(self.stack,1)
        self.status=QLabel('');bar_.addWidget(self.status,1)
        self.auto=QCheckBox('Follow what I am doing');self.auto.setChecked(True);bar_.addWidget(self.auto)
        full=QPushButton('Full screen (F11)');full.clicked.connect(self.full_screen);bar_.addWidget(full)
        QShortcut(QKeySequence('F11'),self).activated.connect(self.full_screen)
        self.timer=ticker(self,self.tick,FRAME_MS);self.show_page('foot')

    def show_page(self,key):
        i=[k for k,_ in self.PAGES].index(key);self.stack.setCurrentIndex(i);self.buttons.button(i).setChecked(True)

    def page(self):return self.PAGES[self.stack.currentIndex()][0]

    def full_screen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def showEvent(self,event):
        self.timer.start();self.tick();super().showEvent(event)
    def hideEvent(self,event):
        self.timer.stop();super().hideEvent(event)

    def tick(self):
        if self.isMinimized():return None
        now=self.clock();view=self.source().live_view(now);still=self.still()
        if view.fresh:
            scene='foot' if view.scene in ('on_foot','eva','downed','dead') else 'flight'
            alarm=hud.missile(view.values) is not None
            # The map stays where you put it; a missile still brings up the Flight page.
            if self.auto.isChecked():
                if alarm and not self.alarm:self.show_page('flight')
                elif scene!=self.scene and self.page()!='map':self.show_page(scene)
            self.scene,self.alarm=scene,alarm
        self.status.setText(view.label if view.fresh else view.status)
        for widget in (self.pages['foot'],self.pages['flight'],self.pages['map'].chart):
            widget.still=still;widget.set_view(view,now)
        return view


def open_hud(window):
    """Open (or raise) the HUD window for the main window's LiveState."""
    dialog=getattr(window,'hud_window',None)
    if dialog is None:
        from .core import DATA
        dialog=HudWindow(lambda:window.live_state,window,data=DATA,still=lambda:getattr(window,'still',False))
        window.hud_window=dialog
    dialog.show();dialog.raise_();dialog.activateWindow()
    return dialog
