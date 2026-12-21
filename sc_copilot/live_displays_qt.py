"""Live displays (Command deck panel and pop-out window): Ship, Quantum, Body and Status tabs drawn with QPainter in Nexus's own vector style.

All art is original and drawn from simple shapes; nothing is read from the game's files. The window follows what you
are doing (flight, combat, mining, salvage, scanning, quantum, on foot) and repaints about 30 times a second while
it is visible. Data comes from `LiveState.live_view` (see live_displays.py for what is real and what is estimated).
"""
import math
import time
from collections import deque
from PySide6.QtCore import QPointF,QRectF,Qt,QTimer
from PySide6.QtGui import QBrush,QColor,QFont,QLinearGradient,QPainter,QPainterPath,QPen,QPolygonF,QRadialGradient
from PySide6.QtWidgets import QCheckBox,QHBoxLayout,QLabel,QPushButton,QVBoxLayout,QWidget
from .motion_qt import Fade
from .situations import AUTO,PINS,ship_shape,tab as scene_tab
from .live_displays import ACTIVITY_LABEL,Attitude,TABS,distance_text,eta_text,pct,perf_rows,quantum_phase,shield_faces,worst,SEVERITY
from .theme import COLORS
from .wheel_guard import ClickTabWidget

FRAME_MS=33;STILL_MS=250   # Reduced motion: repaint only as often as telemetry frames arrive.
SEV_COLOR={'ok':COLORS['ok'],'minor':COLORS['caution'],'serious':'#ffa36b','critical':COLORS['critical']}
ACCENT={'offline':COLORS['muted'],'flight':'#8fc7ff','combat':'#ff7a7a','mining':'#ffc46b','salvage':'#9be29b',
        'scanning':'#7fe3e0','refuel':'#c6b1e4','quantum':'#b59bff','on_foot':'#9fd5ad','eva':'#9fd5ad',
        'downed':COLORS['critical'],'dead':COLORS['critical'],'landing':'#ffce85','landed':'#c6b1e4','hangar':'#c6b1e4','ground':'#d9c08f'}
TAB_TITLES={'ship':'Ship','quantum':'Quantum','body':'Body','status':'Status','tools':'Tools'}
# Original top-down plans, nose up, in a -1..1 box.
SHAPES={
    'spaceship':((0,-1),(.16,-.5),(.24,-.12),(.86,.42),(.86,.6),(.3,.5),(.2,.82),(-.2,.82),(-.3,.5),(-.86,.6),(-.86,.42),(-.24,-.12),(-.16,-.5)),
    'fighter':((0,-1),(.1,-.55),(.17,-.1),(.95,.5),(.95,.66),(.28,.42),(.34,.8),(.12,.7),(-.12,.7),(-.34,.8),(-.28,.42),(-.95,.66),(-.95,.5),(-.17,-.1),(-.1,-.55)),
    'hauler':((-.2,-.95),(.2,-.95),(.3,-.7),(.42,-.55),(.42,.5),(.62,.62),(.62,.85),(-.62,.85),(-.62,.62),(-.42,.5),(-.42,-.55),(-.3,-.7)),
    'industrial':((-.14,-.8),(.14,-.8),(.3,-.45),(.72,-.6),(.78,-.5),(.4,-.1),(.5,.55),(.3,.85),(-.3,.85),(-.5,.55),(-.4,-.1),(-.78,-.5),(-.72,-.6),(-.3,-.45)),
    'ground':((-.42,-.9),(.42,-.9),(.5,-.7),(.5,.85),(-.5,.85),(-.5,-.7)),
    'gravlev':((0,-1),(.14,-.6),(.18,.1),(.32,.45),(.22,.9),(-.22,.9),(-.32,.45),(-.18,.1),(-.14,-.6)),
    'boat':((0,-1),(.36,-.55),(.45,.1),(.42,.9),(-.42,.9),(-.45,.1),(-.36,-.55)),
}


def color(name,alpha=255):
    c=QColor(SEV_COLOR.get(name,ACCENT.get(name,name)));c.setAlpha(alpha);return c


def ship_path(kind,cx,cy,size,sx=1.0,sy=1.0):
    pts=SHAPES.get(kind,SHAPES['spaceship'])
    return QPolygonF([QPointF(cx+x*size*sx,cy+y*size*sy) for x,y in pts])


def text(p,rect,value,size,col=None,align=Qt.AlignmentFlag.AlignCenter,bold=False):
    f=QFont(p.font());f.setPixelSize(max(8,int(size)));f.setBold(bold);p.setFont(f)
    p.setPen(QColor(col or COLORS['text']));p.drawText(rect,int(align),value)


def bar(p,rect,fraction,col,label=None):
    p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(COLORS['field']));p.drawRoundedRect(rect,3,3)
    if fraction is not None:
        r=QRectF(rect);r.setWidth(rect.width()*max(0.0,min(1.0,fraction)));p.setBrush(QColor(col));p.drawRoundedRect(r,3,3)
    if label:text(p,rect,label,rect.height()*0.7)


class Display(QWidget):
    """Base for one tab: holds the latest view and animation clock."""
    def __init__(self,parent=None):
        super().__init__(parent);self.view=None;self.t=0.0;self.now=0.0;self.still=False;self.shape=None;self.setMinimumSize(320,260)
    def set_view(self,view,t):
        self.view=view;self.now=t;self.t=0.0 if self.still else t   # `t` drives decoration only; reduced motion stops it.
        self.update()
    def kind(self,values):
        kind=values.get('vehicle_type','spaceship');return self.shape if kind=='spaceship' and self.shape else kind
    def accent(self):return QColor(ACCENT.get(self.view.scene if self.view else 'offline',COLORS['muted']))
    def begin(self):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g=QLinearGradient(0,0,0,self.height());g.setColorAt(0,QColor('#1a1a22'));g.setColorAt(1,QColor(COLORS['background']))
        p.fillRect(self.rect(),g);return p
    def waiting(self,p,message):
        text(p,QRectF(self.rect()),message,max(13,self.height()*0.045),COLORS['muted']);p.end()


class ShipView(Display):
    """Plan view of your ship. Compass ring turns with the real heading; wings foreshorten with the estimated bank
    and the hull with the estimated climb angle. Shield arcs show each reported face."""
    def __init__(self,parent=None):
        super().__init__(parent);self.attitude=Attitude();self.shown_heading=None;self.shown_bank=0.0;self.shown_climb=0.0
        self.beam=None   # Colour of the fitted laser/head from the Tools tab, if known.

    def set_view(self,view,t,attitude=None):
        if attitude is not None:self.attitude=attitude
        a=self.attitude
        ease=1.0 if self.still else 0.25
        if a.heading is not None:
            self.shown_heading=a.heading if self.shown_heading is None else (self.shown_heading+((a.heading-self.shown_heading+180)%360-180)*ease)%360
        else:self.shown_heading=None
        self.shown_bank+=(a.bank-self.shown_bank)*ease;self.shown_climb+=(a.climb-self.shown_climb)*ease
        super().set_view(view,t)

    def paintEvent(self,_):
        p=self.begin();v=self.view
        if v is None or not v.fresh:return self.waiting(p,'Waiting for game telemetry…\nConnect it in Operations.')
        values=v.values;w,h=self.width(),self.height();cx,cy=w/2,h*0.5;r=min(w,h*0.9)*0.3;acc=self.accent()
        if not any(k in values for k in ('ship_class','heading_raw','speed_raw','hull_pct')):
            return self.waiting(p,'Not in a vehicle.\nThe Body tab shows you on foot.')
        # Estimated horizon behind the ship: tilts with bank, slides with climb.
        p.save();p.translate(cx,cy);p.rotate(-self.shown_bank);off=max(-r,min(r,self.shown_climb/45*r))
        sky=QColor(acc);sky.setAlpha(22);p.setPen(Qt.PenStyle.NoPen);p.setBrush(sky);p.drawRect(QRectF(-w,-h*2+off,w*2,h*2))
        line=QColor(acc);line.setAlpha(70);p.setPen(QPen(line,1.5));p.drawLine(QPointF(-w,off),QPointF(w,off));p.restore()
        # Compass ring: the real heading is at the top.
        heading=self.shown_heading
        p.setPen(QPen(QColor(COLORS['border']),2));p.setBrush(Qt.BrushStyle.NoBrush);p.drawEllipse(QPointF(cx,cy),r*1.25,r*1.25)
        if heading is not None:
            for deg in range(0,360,10):
                ang=math.radians(deg-heading-90);inner=r*(1.17 if deg%30 else 1.12)
                p.setPen(QPen(QColor(COLORS['muted'] if deg%30 else COLORS['text']),1.5 if deg%30 else 2))
                p.drawLine(QPointF(cx+math.cos(ang)*inner,cy+math.sin(ang)*inner),QPointF(cx+math.cos(ang)*r*1.25,cy+math.sin(ang)*r*1.25))
                if deg%90==0:
                    pos=QPointF(cx+math.cos(ang)*r*1.38,cy+math.sin(ang)*r*1.38)
                    text(p,QRectF(pos.x()-14,pos.y()-10,28,20),'NESW'[deg//90],r*0.12,COLORS['text'],bold=True)
            text(p,QRectF(cx-50,max(2,cy-r*1.66),100,r*0.24),f'{heading:03.0f}°',r*0.16,acc.name(),bold=True)
        # Shield arcs (front, back, left, right), or one ring for a bubble.
        faces=shield_faces(values);combat=v.scene=='combat';hit=self.lit(values,'hit')
        spans={4:((45,90),(225,90),(135,90),(-45,90)),2:((0,180),(180,180)),1:((0,360),)}.get(len(faces),())
        for value,(start,span) in zip(faces,spans):
            sev='ok' if value>=60 else 'minor' if value>=35 else 'serious' if value>=15 else 'critical'
            alpha=110+int(90*(0.5+0.5*math.sin(self.t*8))) if combat else 170
            if hit:alpha=255
            pen=QPen(color(sev,alpha),max(3,r*0.07));pen.setCapStyle(Qt.PenCapStyle.FlatCap);p.setPen(pen)
            arc=r*1.02;p.drawArc(QRectF(cx-arc,cy-arc,arc*2,arc*2),int((start+4)*16),int((span-8)*16*max(0.04,value/100)))
            faint=QPen(color(sev,45),max(3,r*0.07));faint.setCapStyle(Qt.PenCapStyle.FlatCap);p.setPen(faint)
            p.drawArc(QRectF(cx-arc,cy-arc,arc*2,arc*2),int((start+4)*16),int((span-8)*16))
        # Activity effects in front of the nose.
        self.effect(p,v.scene,cx,cy,r,acc)
        # The ship: wings foreshorten with bank, hull with climb (both estimates).
        sx=max(0.25,math.cos(math.radians(self.shown_bank)));sy=max(0.35,math.cos(math.radians(self.shown_climb)))
        kind=self.kind(values);speed=values.get('speed_raw',0) or 0
        glow=QRadialGradient(QPointF(cx,cy+r*0.75*sy),r*0.4);boost=values.get('boost_engaged') is True
        gc=QColor('#ffb35c' if boost else acc.name());gc.setAlpha(min(220,40+int(speed/4))+int(25*math.sin(self.t*20)));glow.setColorAt(0,gc);glow.setColorAt(1,QColor(0,0,0,0))
        p.setPen(Qt.PenStyle.NoPen);p.setBrush(glow);p.drawEllipse(QPointF(cx,cy+r*0.8*sy),r*0.45,r*(0.45+(0.3 if boost else 0)))
        hull=values.get('hull_pct');body=QLinearGradient(cx-r,cy,cx+r,cy)
        lo=QColor('#3a3a48');hi=QColor('#8a8aa0')
        bank=self.shown_bank/60
        body.setColorAt(0,hi if bank<0 else lo);body.setColorAt(1,lo if bank<0 else hi);body.setColorAt(0.5,QColor('#6a6a80'))
        p.setBrush(body);p.setPen(QPen(QColor(SEV_COLOR['critical'] if hit else acc),2.5 if hit else 1.5))
        p.drawPolygon(ship_path(kind,cx,cy,r*0.62,sx,sy))
        if hull is not None and hull<100:   # Damage tint grows as the hull falls.
            dmg=QColor(SEV_COLOR['critical']);dmg.setAlpha(int((100-hull)*1.6));p.setBrush(dmg);p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(ship_path(kind,cx,cy,r*0.62,sx,sy))
        # Readouts.
        side=r*0.12;left=QRectF(8,8,w*0.3,h*0.4)
        lines=[('Speed',f'{speed:,.0f} m/s' if 'speed_raw' in values else '—')]
        if 'altitude_raw' in values:lines.append(('Altitude',f"{values['altitude_raw']:,.0f} m"))
        if 'vertical_speed_indicator_raw' in values:lines.append(('Vertical',f"{values['vertical_speed_indicator_raw']:+,.0f} m/s"))
        self.rows(p,left,lines,side,Qt.AlignmentFlag.AlignLeft)
        right=QRectF(w*0.7-8,8,w*0.3,h*0.4);mode=values.get('master_mode','').replace('VEHICLE_MASTER_MODE_','')
        info=[('Ship',v.ship or '—'),('Mode',{'NAVIGATION':'NAV','SCM':'SCM','STEALTH':'Stealth'}.get(mode,'—'))]
        if 'qt_state' in values:info.append(('Quantum',values['qt_state'].title()))
        self.rows(p,right,info,side,Qt.AlignmentFlag.AlignRight)
        bottom=h-max(34,h*0.16)
        bar(p,QRectF(12,bottom,w*0.45-18,max(14,h*0.045)),None if hull is None else hull/100,SEV_COLOR['ok' if (hull or 0)>=60 else 'minor' if (hull or 0)>=35 else 'critical'],'Hull '+('—' if hull is None else f'{hull:.0f}%'))
        shield=values.get('shield_pct')
        bar(p,QRectF(w*0.55,bottom,w*0.45-12,max(14,h*0.045)),None if shield is None else shield/100,'#7fb8ff','Shields '+('—' if shield is None else f'{shield:.0f}%'))
        chips=[]
        gear=values.get('landing_gear','')
        if gear:chips.append(('Gear '+gear.rsplit('_',1)[-1].title(),'minor' if gear.endswith(('DEPLOYING','RETRACTING')) else 'ok'))
        if 'vehicle_lights_enabled' in values:chips.append(('Lights on' if values['vehicle_lights_enabled'] else 'Lights off','ok'))
        if values.get('door_open_state')=='DOOR_OPEN_STATE_OPENED':chips.append(('Doors open','minor'))
        if boost:chips.append(('Boost','minor'))
        for key,label in (('missile','MISSILE'),('hit','HIT'),('proximity','PROXIMITY')):
            if self.lit(values,key):chips.append((label,'critical'))
        x=12
        for label,sev in chips:
            fw=max(60,len(label)*side*0.62+16);rect=QRectF(x,bottom+max(18,h*0.055),fw,max(16,h*0.045))
            c=color(sev,60 if sev=='ok' else 120);p.setBrush(c);p.setPen(QPen(color(sev),1));p.drawRoundedRect(rect,4,4)
            text(p,rect,label,rect.height()*0.62);x+=fw+6
        text(p,QRectF(0,h-18,w,16),f'Heading is live. Climb ≈ {self.shown_climb:+.0f}° and bank ≈ {self.shown_bank:+.0f}° are estimates (the game sends no pitch or roll).',11,COLORS['muted'])
        p.end()

    @staticmethod
    def lit(values,key):
        state=values.get('warning_'+key)
        return isinstance(state,str) and ('_MAJOR_' in state or '_MINOR_' in state)

    def rows(self,p,rect,lines,size,align):
        y=rect.y()
        for label,value in lines:
            text(p,QRectF(rect.x(),y,rect.width(),size*1.2),label.upper(),size*0.75,COLORS['muted'],align|Qt.AlignmentFlag.AlignTop)
            text(p,QRectF(rect.x(),y+size*1.05,rect.width(),size*1.6),value,size*1.15,COLORS['text'],align|Qt.AlignmentFlag.AlignTop,bold=True)
            y+=size*2.8

    def effect(self,p,activity,cx,cy,r,acc):
        t=self.t;nose=QPointF(cx,cy-r*0.62)
        if self.beam is not None and activity in ('mining','salvage'):acc=QColor(self.beam)
        if activity=='mining':   # Pulsing beam from the nose into a rock.
            width=r*0.05*(0.7+0.3*math.sin(t*14));beam=QColor(acc);beam.setAlpha(200)
            p.setPen(QPen(beam,width));p.drawLine(nose,QPointF(cx,cy-r*1.0))
            p.setBrush(QColor('#6b5a4a'));p.setPen(QPen(acc,1.5));p.drawEllipse(QPointF(cx,cy-r*1.08),r*0.1,r*0.08)
        elif activity=='salvage':   # Two beams sweeping a hull panel.
            sweep=math.sin(t*2)*r*0.25;beam=QColor(acc);beam.setAlpha(170);p.setPen(QPen(beam,r*0.025))
            for dx in (-r*0.12,r*0.12):p.drawLine(QPointF(cx+dx,cy-r*0.5),QPointF(cx+sweep+dx,cy-r*1.05))
        elif activity=='scanning':   # Expanding pings.
            p.setBrush(Qt.BrushStyle.NoBrush)
            for i in range(3):
                phase=(t*0.6+i/3)%1;c=QColor(acc);c.setAlpha(int(200*(1-phase)));p.setPen(QPen(c,2));p.drawEllipse(QPointF(cx,cy),r*phase*1.2,r*phase*1.2)
        elif activity=='combat':   # Reticle ahead of the nose.
            c=QColor(acc);c.setAlpha(200);p.setPen(QPen(c,2));p.setBrush(Qt.BrushStyle.NoBrush);ry=cy-r*0.95;s=r*0.1*(1+0.1*math.sin(t*10))
            p.drawEllipse(QPointF(cx,ry),s,s)
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):p.drawLine(QPointF(cx+dx*s*0.6,ry+dy*s*0.6),QPointF(cx+dx*s*1.6,ry+dy*s*1.6))
        elif activity in ('landing','landed','hangar'):   # Pad outline; chevrons run down to it while the gear is down in flight.
            c=QColor(acc);c.setAlpha(150);p.setPen(QPen(c,2,Qt.PenStyle.DashLine));p.setBrush(Qt.BrushStyle.NoBrush);s=r*0.78;p.drawRoundedRect(QRectF(cx-s,cy-s,s*2,s*2),r*0.12,r*0.12)
            if activity=='landing':
                for i in range(3):
                    d=(t*0.7+i/3)%1;c=QColor(acc);c.setAlpha(int(220*math.sin(math.pi*d)));p.setPen(QPen(c,3))
                    for side in (-1,1):
                        x=cx+side*s*0.84;y=cy-s*0.6+s*1.1*d;w=r*0.07;p.drawPolyline([QPointF(x-w,y-w),QPointF(x,y),QPointF(x+w,y-w)])
        elif activity=='refuel':
            pen=QPen(acc,r*0.03,Qt.PenStyle.DashLine);pen.setDashOffset(-t*20);p.setPen(pen);p.drawLine(nose,QPointF(cx,cy-r*1.1))


class QuantumView(Display):
    """Spool and calibration rings while aligning; a tunnel the ship stretches into while traveling; a flash on exit."""
    def __init__(self,parent=None):
        super().__init__(parent);self.phase=None;self.start_km=None;self.exit_at=None

    def set_view(self,view,t):
        phase=quantum_phase(view.values) if view and view.fresh else None
        if self.phase=='traveling' and phase!='traveling':self.exit_at=t
        km=view.values.get('qt_remaining_km') if view else None
        if phase=='traveling' and isinstance(km,(int,float)):self.start_km=km if self.start_km is None else max(self.start_km,km)
        elif phase!='traveling':self.start_km=None
        self.phase=phase;super().set_view(view,t)

    def paintEvent(self,_):
        p=self.begin();v=self.view
        if v is None or not v.fresh:return self.waiting(p,'Waiting for game telemetry…')
        values=v.values;w,h=self.width(),self.height();cx,cy=w/2,h*0.46;r=min(w,h)*0.27;acc=QColor(ACCENT['quantum']);t=self.t
        kind=self.kind(values);phase=self.phase;dest=values.get('qt_destination')
        if phase=='traveling':
            # Tunnel: streaks fly outward from the vanishing point, rings expand.
            for i in range(36):
                ang=i*2.399963;d=(t*0.9+i*0.137)%1;d2=min(1,d+0.08)
                c=QColor(acc if i%3 else '#e9e2ff');c.setAlpha(int(230*d));p.setPen(QPen(c,1+2.5*d))
                far=max(w,h)*0.75
                p.drawLine(QPointF(cx+math.cos(ang)*far*d*d,cy+math.sin(ang)*far*d*d),QPointF(cx+math.cos(ang)*far*d2*d2,cy+math.sin(ang)*far*d2*d2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for i in range(5):
                d=(t*0.5+i/5)%1;c=QColor(acc);c.setAlpha(int(120*d));p.setPen(QPen(c,2));p.drawEllipse(QPointF(cx,cy),max(w,h)*0.7*d*d,max(w,h)*0.45*d*d)
            glow=QRadialGradient(QPointF(cx,cy+r*0.3),r*0.9);gc=QColor(acc);gc.setAlpha(150);glow.setColorAt(0,gc);glow.setColorAt(1,QColor(0,0,0,0))
            p.setPen(Qt.PenStyle.NoPen);p.setBrush(glow);p.drawEllipse(QPointF(cx,cy+r*0.3),r*0.6,r*1.1)
            p.setBrush(QColor('#d8d0ff'));p.setPen(QPen(QColor('#ffffff'),1.5));p.drawPolygon(ship_path(kind,cx,cy,r*0.42,0.72,1.55+0.05*math.sin(t*12)))
            text(p,QRectF(0,h*0.015,w,h*0.08),'QUANTUM TRAVEL'+(f' → {dest}' if dest else ''),h*0.05,'#e9e2ff',bold=True)
            eta,km=values.get('qt_eta_s'),values.get('qt_remaining_km')
            text(p,QRectF(0,h*0.78,w/2,h*0.1),eta_text(eta),h*0.07,COLORS['text'],bold=True)
            text(p,QRectF(w/2,h*0.78,w/2,h*0.1),distance_text(km),h*0.07,COLORS['text'],bold=True)
            text(p,QRectF(0,h*0.87,w/2,h*0.05),'TIME LEFT',h*0.03,COLORS['muted']);text(p,QRectF(w/2,h*0.87,w/2,h*0.05),'DISTANCE LEFT',h*0.03,COLORS['muted'])
            if self.start_km and isinstance(km,(int,float)):bar(p,QRectF(w*0.1,h*0.94,w*0.8,h*0.025),1-km/self.start_km,ACCENT['quantum'])
            return p.end()
        exiting=self.exit_at is not None and not self.still and 0<=self.now-self.exit_at<1.2
        if exiting:   # Drop out: a flash shrinking back to the ship.
            k=(self.now-self.exit_at)/1.2;c=QColor('#ffffff');c.setAlpha(int(200*(1-k)));p.setPen(Qt.PenStyle.NoPen);p.setBrush(c);p.drawEllipse(QPointF(cx,cy),r*2*(1-k)+r*0.2,r*1.2*(1-k)+r*0.2)
        stretch=1.55-0.55*min(1,(self.now-self.exit_at)/1.2) if exiting else 1.0
        if phase in ('spooling','calibrating'):
            spool=values.get('qt_spool_pct',0)/100;cal=values.get('qt_calibration_pct',0)/100
            for radius,fraction,label,col in ((r*1.25,spool,'SPOOL','#b59bff'),(r*1.05,cal,'CALIBRATION','#7fe3e0')):
                pen=QPen(QColor(COLORS['field']),r*0.08);pen.setCapStyle(Qt.PenCapStyle.FlatCap);p.setPen(pen);p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx,cy),radius,radius)
                pen.setColor(QColor(col));p.setPen(pen);p.drawArc(QRectF(cx-radius,cy-radius,radius*2,radius*2),90*16,-int(360*16*fraction))
            glow=QRadialGradient(QPointF(cx,cy),r*0.8);gc=QColor(acc);gc.setAlpha(int(60+120*spool*(0.8+0.2*math.sin(t*10))));glow.setColorAt(0,gc);glow.setColorAt(1,QColor(0,0,0,0))
            p.setPen(Qt.PenStyle.NoPen);p.setBrush(glow);p.drawEllipse(QPointF(cx,cy),r*0.8,r*0.8)
            text(p,QRectF(0,h*0.015,w,h*0.08),('Spooling' if phase=='spooling' else 'Calibrating')+(f' → {dest}' if dest else ''),h*0.05,'#e9e2ff',bold=True)
            text(p,QRectF(0,h*0.8,w/2,h*0.1),f'Spool {spool*100:.0f}%',h*0.05,'#b59bff',bold=True)
            text(p,QRectF(w/2,h*0.8,w/2,h*0.1),f'Calibration {cal*100:.0f}%',h*0.05,'#7fe3e0',bold=True)
        else:
            label={'cooldown':'Quantum drive cooling down','idle':'Quantum drive ready','off':'Quantum drive off'}.get(phase,'No quantum drive reported')
            if exiting:label='Arrived'+(f' at {dest}' if dest else '')
            text(p,QRectF(0,h*0.015,w,h*0.08),label,h*0.05,COLORS['text'],bold=True)
            fuel=values.get('quantum_fuel_pct')
            if fuel is not None:bar(p,QRectF(w*0.2,h*0.82,w*0.6,h*0.05),fuel/100,ACCENT['quantum'],f'Quantum fuel {fuel:.0f}%')
        p.setBrush(QColor('#8a8aa0'));p.setPen(QPen(acc,1.5));p.drawPolygon(ship_path(kind,cx,cy,r*0.42,1/max(1,stretch**0.5),stretch))
        p.end()


class BodyView(Display):
    """An original line figure tinted by overall health, a heartbeat trace at the reported rate and condition tags
    pointing at the matching part of the body. The game reports overall health, not injuries per limb."""
    AREAS={'head':(0,-0.78),'chest':(0,-0.38),'heart':(0.08,-0.36),'stomach':(0,-0.1),'body':(0,-0.25)}

    def paintEvent(self,_):
        p=self.begin();v=self.view
        if v is None or not v.fresh:return self.waiting(p,'Waiting for game telemetry…')
        values=v.values;w,h=self.width(),self.height();fx,fy=w*0.28,h*0.52;s=min(w*0.5,h)*0.42;t=self.t
        conds=v.conditions;sev=SEVERITY[worst(conds)];health=pct(values,'health');dead=v.life=='dead'
        tint=QColor(COLORS['muted'] if dead else SEV_COLOR['ok' if health is None else 'ok' if health>=75 else 'minor' if health>=50 else 'serious' if health>=25 else 'critical'])
        pulse=0.5+0.5*math.sin(t*(6 if sev in ('serious','critical') else 2))
        # Figure from primitives (head, torso, limbs).
        p.save();p.translate(fx,fy)
        if v.life=='downed':p.rotate(80)
        fill=QColor(tint);fill.setAlpha(70+int(40*pulse) if sev!='ok' else 80)
        limb=QPen(QColor(tint),s*0.13);limb.setCapStyle(Qt.PenCapStyle.RoundCap);p.setPen(limb)
        for a,b in (((-.2,-.5),(-.36,-.08)),((.2,-.5),(.36,-.08)),((-.36,-.08),(-.4,.22)),((.36,-.08),(.4,.22)),
                    ((-.1,.05),(-.14,.5)),((.1,.05),(.14,.5)),((-.14,.5),(-.15,.92)),((.14,.5),(.15,.92))):
            p.drawLine(QPointF(a[0]*s,a[1]*s),QPointF(b[0]*s,b[1]*s))
        torso=QPainterPath();torso.moveTo(-.24*s,-.58*s);torso.lineTo(.24*s,-.58*s);torso.lineTo(.16*s,.08*s);torso.lineTo(-.16*s,.08*s);torso.closeSubpath()
        p.setPen(QPen(QColor(tint),2));p.setBrush(fill);p.drawPath(torso);p.drawEllipse(QPointF(0,-.78*s),.13*s,.15*s)
        heart=values.get('actor_heart_rate_raw')
        if isinstance(heart,(int,float)) and heart>0 and not dead:   # Heart glows on each beat.
            beat=(t*heart/60)%1;c=QColor(SEV_COLOR['critical']);c.setAlpha(int(255*max(0,1-beat*3)));p.setBrush(c);p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(.07*s,-.38*s),.05*s,.05*s)
        p.restore()
        # Condition tags with leader lines to the area they concern.
        tx=w*0.52;y=h*0.1;row=max(26,h*0.075)
        text(p,QRectF(tx,y-row*0.9,w-tx-8,row),'Health '+('—' if health is None else f'{health:.0f}%'),row*0.7,tint.name(),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,bold=True)
        y+=row*0.4
        for c in conds[:7]:
            ax,ay=self.AREAS.get(c.area,(0,0))
            if v.life!='downed':
                line=QColor(SEV_COLOR[c.severity]);line.setAlpha(140);p.setPen(QPen(line,1.2));p.drawLine(QPointF(fx+ax*s,fy+ay*s),QPointF(tx-6,y+row/2))
            rect=QRectF(tx,y,w-tx-10,row*0.9);bg=color(c.severity,50);p.setBrush(bg);p.setPen(QPen(color(c.severity),1.2));p.drawRoundedRect(rect,5,5)
            text(p,rect.adjusted(8,0,-8,0),c.label,row*0.4,COLORS['text'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,bold=True)
            text(p,rect.adjusted(8,0,-8,0),f'{c.detail} · {c.severity}',row*0.34,SEV_COLOR[c.severity],Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
            y+=row
        if not conds:text(p,QRectF(tx,y,w-tx-8,row),'No conditions reported',row*0.42,SEV_COLOR['ok'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter);y+=row
        # Vitals table.
        rows=[]
        for gauge,label in (('oxygen','Oxygen'),('hunger','Food'),('thirst','Water')):
            value=pct(values,gauge)
            if value is not None:rows.append((label,f'{value:.0f}%'))
        if isinstance(heart,(int,float)):rows.append(('Heart',f'{heart:.0f} bpm'))
        temp=values.get('actor_body_temperature_current')
        if isinstance(temp,(int,float)):rows.append(('Body temp',f'{temp:.1f} °C'))
        ext=values.get('environment_temperature_raw')
        if isinstance(ext,(int,float)):rows.append(('Outside',f'{ext:.0f} °C'))
        if 'environment_breathable' in values:rows.append(('Air','Breathable' if values['environment_breathable'] else 'Not breathable'))
        for key,label,fmt in (('actor_gravity_raw','Gravity','{:.2f} g'),('actor_pressure_raw','Pressure','{:.2f} atm')):
            if isinstance(values.get(key),(int,float)):rows.append((label,fmt.format(values[key])))
        y=max(y+row*0.3,h*0.62);cw=(w-tx-10)/2
        fit=max(0,int((h-40-y)/(row*0.8)))*2
        for i,(label,value) in enumerate(rows[:fit]):
            cell=QRectF(tx+(i%2)*cw,y+(i//2)*row*0.8,cw,row*0.8)
            text(p,cell,label,row*0.3,COLORS['muted'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop)
            text(p,cell.adjusted(0,row*0.28,0,0),value,row*0.4,COLORS['text'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop,bold=True)
        # Heartbeat trace along the bottom.
        if isinstance(heart,(int,float)) and heart>0 and not dead:
            path=QPainterPath();base=h-26;span=w*0.45
            for i in range(121):
                x=8+span*i/120;phase=((i/120)*3+t*heart/60)%1
                dy=-18 if 0.1<phase<0.13 else 10 if 0.13<phase<0.16 else -4 if 0.3<phase<0.36 else 0
                path.lineTo(x,base+dy) if i else path.moveTo(x,base+dy)
            p.setPen(QPen(QColor(SEV_COLOR['critical']),1.6));p.setBrush(Qt.BrushStyle.NoBrush);p.drawPath(path)
        text(p,QRectF(0,h-16,w,14),'The game reports overall health, not injuries per body part. Tag limits are Nexus\'s own.',11,COLORS['muted'])
        p.end()


class StatusView(Display):
    """Crime stat, law and the game's own performance statistics with short history lines."""
    def __init__(self,parent=None):
        super().__init__(parent);self.history={k:deque(maxlen=150) for k in ('perf_fps','net_ping_ms','server_fps')};self.sampled=None

    def set_view(self,view,t):
        if view is not None and view.fresh and (self.sampled is None or t-self.sampled>=0.5):
            self.sampled=t
            for key,items in self.history.items():
                value=view.values.get(key)
                if isinstance(value,(int,float)):items.append(value)
        super().set_view(view,t)

    def paintEvent(self,_):
        p=self.begin();v=self.view
        if v is None or not v.fresh:return self.waiting(p,'Waiting for game telemetry…')
        values=v.values;w,h=self.width(),self.height();row=max(24,h*0.07)
        crime=v.crime;armistice=values.get('armistice_zone')
        box=QRectF(10,10,w*0.38,h*0.34);sev='ok' if not crime else 'minor' if crime<=2 else 'critical'
        p.setBrush(color(sev,40));p.setPen(QPen(color(sev),1.5));p.drawRoundedRect(box,8,8)
        text(p,QRectF(box.x(),box.y()+6,box.width(),row*0.8),'CRIMESTAT',row*0.4,COLORS['muted'])
        text(p,QRectF(box.x(),box.y()+row*0.8,box.width(),box.height()*0.45),'—' if crime is None else str(crime),box.height()*0.35,SEV_COLOR[sev],bold=True)
        for i in range(5):
            on=crime is not None and i<crime;c=color(sev if on else 'ok',255 if on else 40)
            if on and sev=='critical':c.setAlpha(150+int(105*math.sin(self.t*6)))
            p.setBrush(c);p.setPen(Qt.PenStyle.NoPen);d=box.width()/7;p.drawRoundedRect(QRectF(box.x()+d*(i+1)-d*0.35,box.bottom()-row*1.1,d*0.7,row*0.5),3,3)
        law=[]
        if armistice is not None:law.append('Armistice zone' if armistice else 'Outside armistice')
        if values.get('jurisdiction'):law.append(values['jurisdiction'])
        if values.get('location_names'):law.append(' › '.join(values['location_names'][-3:]))
        for i,line in enumerate(law):
            text(p,QRectF(w*0.42,14+i*row,w*0.56,row),line,row*0.5,COLORS['text'] if i else (SEV_COLOR['ok'] if armistice else SEV_COLOR['minor']),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,bold=i==0)
        rows=perf_rows(values);top=h*0.4
        if not rows:
            text(p,QRectF(10,top,w-20,h*0.4),'Game performance needs the game\'s telemetry debug info.\nSet server.game.telemetry.debug.displayinfo in user.cfg (or the matching game telemetry option), then reconnect.',row*0.45,COLORS['muted'])
            return p.end()
        cw=(w-20)/3
        for i,(label,value,sev) in enumerate(rows):
            cell=QRectF(10+(i%3)*cw,top+(i//3)*row*1.5,cw-6,row*1.4)
            p.setBrush(color(sev,30));p.setPen(QPen(color(sev,160),1));p.drawRoundedRect(cell,5,5)
            text(p,cell.adjusted(8,2,-8,0),label,row*0.34,COLORS['muted'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop)
            text(p,cell.adjusted(8,0,-8,-2),value,row*0.55,SEV_COLOR[sev],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignBottom,bold=True)
        gy=top+((len(rows)+2)//3)*row*1.5+6;gh=max(30,h-gy-24);gw=(w-30)/3
        for i,(key,label) in enumerate((('perf_fps','FPS'),('net_ping_ms','Ping'),('server_fps','Server FPS'))):
            self.graph(p,QRectF(10+i*(gw+5),gy,gw,gh),self.history[key],label)
        p.end()

    def graph(self,p,rect,items,label):
        p.setPen(QPen(QColor(COLORS['border']),1));p.setBrush(QColor(COLORS['surface']));p.drawRoundedRect(rect,5,5)
        text(p,rect.adjusted(6,2,0,0),label,11,COLORS['muted'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop)
        if len(items)<2:return
        top=max(items) or 1;path=QPainterPath()
        for i,value in enumerate(items):
            x=rect.x()+4+(rect.width()-8)*i/(items.maxlen-1);y=rect.bottom()-4-(rect.height()-20)*value/top
            path.lineTo(x,y) if i else path.moveTo(x,y)
        p.setPen(QPen(QColor(ACCENT['flight']),1.5));p.setBrush(Qt.BrushStyle.NoBrush);p.drawPath(path)


class ActivityBadge(QWidget):
    """Animated icon for what you are doing now."""
    def __init__(self,parent=None):
        super().__init__(parent);self.activity='offline';self.t=0.0;self.setFixedSize(200,34)
    def set_activity(self,activity,t):self.activity=activity;self.t=t;self.update()
    def paintEvent(self,_):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);acc=QColor(ACCENT.get(self.activity,COLORS['muted']))
        bg=QColor(acc);bg.setAlpha(40);p.setBrush(bg);p.setPen(QPen(acc,1.2));p.drawRoundedRect(QRectF(1,1,self.width()-2,self.height()-2),8,8)
        c=QPointF(17,17);t=self.t;a=self.activity;p.setPen(QPen(acc,2));p.setBrush(Qt.BrushStyle.NoBrush)
        if a=='quantum':
            for i in range(3):d=(t*1.5+i/3)%1;p.drawEllipse(c,3+9*d,3+9*d)
        elif a in ('on_foot','eva','downed','dead'):
            p.drawEllipse(QPointF(17,8),3,3);p.drawLine(QPointF(17,11),QPointF(17,21));step=4*math.sin(t*6) if a=='on_foot' else 0
            p.drawLine(QPointF(17,21),QPointF(13+step,29));p.drawLine(QPointF(17,21),QPointF(21-step,29));p.drawLine(QPointF(11,15),QPointF(23,15))
        elif a=='combat':
            s=7+math.sin(t*8);p.drawEllipse(c,s,s);p.drawLine(QPointF(17,3),QPointF(17,9));p.drawLine(QPointF(17,25),QPointF(17,31));p.drawLine(QPointF(3,17),QPointF(9,17));p.drawLine(QPointF(25,17),QPointF(31,17))
        elif a=='mining':
            p.drawLine(QPointF(8,26),QPointF(24,10));p.drawEllipse(QPointF(26,8),3+math.sin(t*12),3+math.sin(t*12))
        elif a=='scanning':
            ang=t*4;p.drawEllipse(c,11,11);p.drawLine(c,QPointF(17+11*math.cos(ang),17+11*math.sin(ang)))
        elif a=='offline':p.drawEllipse(c,8,8)
        else:p.setBrush(acc);p.drawPolygon(ship_path('spaceship',17,17+math.sin(t*3),11))
        text(p,QRectF(36,0,self.width()-40,self.height()),ACTIVITY_LABEL.get(a,a).upper(),14,acc.name(),Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter,bold=True)
        p.end()


class LiveDisplaysPanel(QWidget):
    """The live displays as one widget: built into the Command deck and also shown in the pop-out window.
    Auto-switch moves to the tab that fits what you start doing; you can still pick any tab yourself, and it only
    moves again when your situation changes (situations.Follower keeps that steady). `mode` returns the window's display mode
    and whether motion is reduced. Repaints only while visible."""
    def __init__(self,state,parent=None,*,clock=time.monotonic,kb=None,fits=None,pop_out=None,mode=None):
        super().__init__(parent);self.mode=mode or (lambda:(AUTO,False));self.shown_mode=AUTO;self.still=False;self.source=state if callable(state) else (lambda:state);self.clock=clock;self.attitude=Attitude();self.attitude_at=None
        self.last=None   # (scene, ship class) last shown from a fresh frame
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);top=QHBoxLayout();layout.addLayout(top)
        self.badge=ActivityBadge();top.addWidget(self.badge)
        self.status=QLabel('');self.status.setStyleSheet(f"color: {COLORS['muted']};");top.addWidget(self.status,1)
        self.auto=QCheckBox('Switch tabs with activity');self.auto.setChecked(True)
        self.auto.setToolTip('Jump to the Quantum tab when you spool, Body when you leave your seat, Ship when you fly, mine, salvage or fight.');top.addWidget(self.auto)
        self.pop_out_button=None
        if pop_out is not None:
            self.pop_out_button=QPushButton('Pop out (Ctrl+L)');self.pop_out_button.setToolTip('Open the live displays in their own window, for a second monitor.')
            self.pop_out_button.clicked.connect(pop_out);top.addWidget(self.pop_out_button)
        self.tabs=ClickTabWidget();layout.addWidget(self.tabs,1)   # Mouse wheel scrolls the page, not the tabs.
        from .tool_fit_qt import ToolsView
        self.views={'ship':ShipView(),'quantum':QuantumView(),'body':BodyView(),'status':StatusView(),'tools':ToolsView(kb,fits)}
        for key in TABS:self.tabs.addTab(self.views[key],TAB_TITLES[key])
        self.fade=Fade(self.tabs)
        self.timer=QTimer(self);self.timer.setInterval(FRAME_MS);self.timer.timeout.connect(self.tick)

    def showEvent(self,event):
        self.timer.start();self.tick();super().showEvent(event)
    def hideEvent(self,event):
        self.timer.stop();super().hideEvent(event)

    def set_still(self,still):
        if still==self.still:return
        self.still=still;self.timer.setInterval(STILL_MS if still else FRAME_MS)
        for widget in self.views.values():widget.still=still

    def show_tab(self,scene,changed):
        """Fade from the display as it was painted last to the tab for `scene` (None keeps the tab)."""
        old=self.tabs.currentWidget();target=old if scene is None else self.views[scene_tab(scene)]
        if (target is not old or changed) and self.isVisible() and not self.still:
            picture=old.grab();self.tabs.setCurrentWidget(target);area=target.rect();area.moveTo(target.mapTo(self.tabs,area.topLeft()))
            self.fade.start(picture,area,ACCENT.get(scene or self.last and self.last[0],COLORS['accent']))
        else:self.tabs.setCurrentWidget(target)

    def tick(self):
        if self.window().isMinimized():return None
        now=self.clock();mode,still=self.mode();self.set_still(still);view=self.source().live_view(now)
        if self.attitude_at is None or now-self.attitude_at>=0.25:   # Frames are forwarded at 4 per second.
            self.attitude.update(view.values,now);self.attitude_at=now
        if mode!=self.shown_mode:   # Pinning shows that tab once; you can still click another.
            self.shown_mode=mode
            if mode in PINS:self.show_tab(mode,False)
            elif mode==AUTO:self.last=None
        key=(view.scene,view.values.get('ship_class'))
        if view.fresh and key!=self.last:   # A telemetry gap changes nothing: the tab and your own pick stay.
            first=self.last is None;moved=first or key[0]!=self.last[0];self.last=key
            self.show_tab(view.scene if moved and mode==AUTO and self.auto.isChecked() else None,not first)
        shape=ship_shape(self.views['tools'].ship)
        for name in ('ship','quantum'):self.views[name].shape=shape
        self.badge.set_activity(view.scene,0.0 if still else now)
        self.status.setText(view.status if not view.fresh else '  ·  '.join(x for x in (view.ship,'CrimeStat '+str(view.crime) if view.crime else None) if x))
        for key,widget in self.views.items():
            if key=='ship':widget.beam=self.views['tools'].beam();widget.set_view(view,now,self.attitude)
            elif widget.isVisible() or key in ('quantum','status','tools'):widget.set_view(view,now)   # These keep history or caches.
        return view


class LiveDisplaysWindow(QWidget):
    """Pop-out window (good on a second monitor) holding its own LiveDisplaysPanel."""
    def __init__(self,state,parent=None,*,clock=time.monotonic,kb=None,fits=None,mode=None):
        super().__init__(parent,Qt.WindowType.Window)
        self.setWindowTitle('Nexus · Live displays');self.resize(900,620)
        layout=QVBoxLayout(self);self.panel=LiveDisplaysPanel(state,self,clock=clock,kb=kb,fits=fits,mode=mode);layout.addWidget(self.panel)
        # Same names as the panel, so callers and tests can use either.
        self.timer=self.panel.timer;self.tabs=self.panel.tabs;self.views=self.panel.views;self.auto=self.panel.auto
        self.badge=self.panel.badge;self.status=self.panel.status
    def tick(self):return self.panel.tick()


def window_fits(window):
    """One saved-fit store per main window, shared by the built-in panel and the pop-out, so an edit shows in both."""
    fits=getattr(window,'tool_fits',None)
    if fits is None:
        from .core import DATA
        from .tool_fit import Fits
        fits=window.tool_fits=Fits(str(DATA/'tool_fits.json'))
    return fits


def window_mode(window):
    """(display mode, reduced motion) of the main window, read on every tick."""
    return lambda:(getattr(window,'display_mode',AUTO),getattr(window,'still',False))


def embedded_panel(window):
    """The panel built into the main window's Command deck; reads the window's LiveState every frame
    (the LiveState is replaced on each connect)."""
    return LiveDisplaysPanel(lambda:window.live_state,kb=getattr(window,'kb',None),fits=window_fits(window),mode=window_mode(window),pop_out=lambda:open_live_displays(window))


def open_live_displays(window):
    """Open (or raise) the pop-out Live displays window for the main window's LiveState."""
    dialog=getattr(window,'live_displays_window',None)
    if dialog is None:
        # The window's LiveState is replaced on each connect, so read it through the window every frame.
        dialog=LiveDisplaysWindow(lambda:window.live_state,window,kb=getattr(window,'kb',None),fits=window_fits(window),mode=window_mode(window))
        window.live_displays_window=dialog
    dialog.show();dialog.raise_();dialog.activateWindow()
    return dialog
