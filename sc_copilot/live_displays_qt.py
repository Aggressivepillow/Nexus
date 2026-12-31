"""Live displays (Command deck panel and pop-out window): Ship, Quantum, Body and Status tabs drawn with QPainter in Nexus's own vector style.

The drawing kit is paint_qt.py. The window follows what you are doing (flight, combat, mining, salvage, scanning,
quantum, on foot) and repaints up to 60 times a second while it is visible, less often when drawing gets slow
(motion.Pacer). Gauges and dials glide between telemetry frames; percentages in words always show the reported value.
Data comes from `LiveState.live_view` (see live_displays.py for what is real and what is estimated).
"""
import math
import time
from collections import deque
from PySide6.QtCore import QPointF,QRectF,QSize,Qt
from PySide6.QtGui import QColor,QLinearGradient,QPainter,QPainterPath,QPen,QTransform
from PySide6.QtWidgets import QCheckBox,QHBoxLayout,QLabel,QPushButton,QVBoxLayout,QWidget
from .motion import Pacer,clamp,ease_in_out,mix
from .motion_qt import ticker
from .core import DATA
from .ship_hologram import SPANS,arc_points,ring as shield_ring
from .ship_hologram_qt import Hologram
from .paint_qt import (ACCENT,CENTER,LEFT,NO_BRUSH,NO_PEN,RIGHT,SEV_COLOR,Display,Stars,arc,bar,blend,card,color,draw_ship,halo,ship_path,text)
from .situations import AUTO,PINS,ship_shape,tab as scene_tab
from .live_displays import ACTIVITY_LABEL,Attitude,TABS,distance_text,eta_text,pct,perf_rows,quantum_phase,shield_faces,worst,SEVERITY,INJURY_LEVEL
from .theme import SCREEN as COLORS      # a cockpit screen: dark in the light look too
from .wheel_guard import ClickTabWidget

FRAME_MS=Pacer.STEPS[0][0];STILL_MS=250   # Reduced motion: repaint only as often as telemetry frames arrive.
IDLE_MS,AWAY_MS=50,33   # Slowest frame while there is nothing live to show, and while another window (the game) has focus.
TAB_TITLES={'ship':'Ship','quantum':'Quantum','body':'Body','status':'Status','tools':'Tools'}
FLASH_S=0.7
TILT=0.45   # The hologram leans less than the estimate, so the shield ring stays easy to read.


def fall_color(value,ok=60,minor=35,serious=15):
    """Colour for a falling percentage. Each band keeps its own colour and melts into the next over its last 3 points."""
    for high,a,b in ((serious,'critical','serious'),(minor,'serious','minor'),(ok,'minor','ok')):
        if value<high:return blend(SEV_COLOR[a],SEV_COLOR[b],clamp((value-high+3)/3))
    return QColor(SEV_COLOR['ok'])


def signed(value,unit):
    value=round(value);return f'{value:+,d}{unit}' if value else '0'+unit   # Never "-0".


class ShipView(Display):
    """Plan view of your ship. Compass ring turns with the real heading and the stars slide past at your real speed; wings
    foreshorten with the estimated bank and the hull with the estimated climb angle. Shield arcs show each reported face,
    and a face that just lost strength flashes. When the add-on has converted the ship you are in, it is shown as a
    hologram seen from behind, with the shield sides as a ring around it; any other ship keeps the flat outline."""
    def __init__(self,parent=None,*,hologram=None):
        super().__init__(parent);self.hologram=hologram or Hologram(DATA);self.attitude=Attitude();self.shown_heading=None;self.shown_bank=0.0;self.shown_climb=0.0
        self.stars=Stars();self.pace=0.0;self.faces=();self.shown_faces=();self.struck={}
        self.beam=None   # Colour of the fitted laser/head from the Tools tab, if known.

    def set_view(self,view,t,attitude=None):
        if attitude is not None:self.attitude=attitude
        super().set_view(view,t);a=self.attitude;values=view.values if view else {}
        self.shown_heading=self.follow('heading',a.heading,wrap=360.0)
        self.shown_bank=self.follow('bank',a.bank,settle=0.7);self.shown_climb=self.follow('climb',a.climb,settle=0.7)
        speed=values.get('speed_raw') or 0;self.pace=self.follow('pace',0.0 if values.get('landed') is True else 0.05*math.log1p(abs(speed)/8),settle=0.9)
        if not self.still:self.stars.move(self.shown_heading,self.pace,self.dt)
        faces=shield_faces(values)
        if len(faces)==len(self.faces):
            for i,(old,new) in enumerate(zip(self.faces,faces)):
                if new<old-0.5:self.struck[i]=t
        else:self.struck={}
        self.faces=faces;self.shown_faces=tuple(self.follow(f'face{len(faces)}{i}',v,settle=0.35) for i,v in enumerate(faces))

    def draw(self,p):
        v=self.view
        if v is None or not v.fresh:return self.waiting(p,'Waiting for game telemetry…\nConnect it in Operations.')
        values=v.values;w,h=self.width(),self.height();u=self.unit();acc=self.tint
        if not any(k in values for k in ('ship_class','heading_raw','speed_raw','hull_pct')):
            return self.waiting(p,'Not in a vehicle\nThe Body tab shows you on foot.')
        side=max(u*8.2,min(u*15,w*0.27));foot=u*1.25;cx,cy=w/2,(h-foot)/2+u*0.5
        ring=max(40.0,min((w-2*side)/2-u*1.6,(h-foot)/2-u*1.9));r=ring/1.25;t=self.t;heading=self.shown_heading
        self.stars.draw(p,w,h,cx,cy,heading,self.pace,blend(acc,'#ffffff',0.55))
        self.horizon(p,cx,cy,ring,acc);self.compass(p,cx,cy,ring,u,heading,acc)
        hit=self.lit(values,'hit');solid=self.hologram.ready(values.get('ship_class'))
        if not solid:self.shields(p,cx,cy,r,v.scene=='combat',hit)
        self.effect(p,v.scene,cx,cy,r,acc)
        speed=values.get('speed_raw',0) or 0;boost=self.follow('boost',1.0 if values.get('boost_engaged') is True else 0.0,settle=0.3)
        hull=values.get('hull_pct');beat=0.5+0.5*math.sin(t*9)
        sx=max(0.25,math.cos(math.radians(self.shown_bank)));sy=max(0.35,math.cos(math.radians(self.shown_climb)))
        thrust=0.0 if values.get('landed') is True else clamp(self.pace/0.24)
        rim=blend(acc,SEV_COLOR['critical'],0.5+0.5*beat) if hit else acc
        if solid:
            if hull is not None and not hit:rim=blend(rim,SEV_COLOR['critical'],clamp((60-hull)/60))   # A damaged hull turns red.
            self.solid_ship(p,cx,cy,ring,rim,v.scene=='combat',hit)
            if (getattr(self.hologram,'shown',None) or {}).get('schematic'):
                p.save();p.setPen(rim);p.drawText(12,self.height()-12,'SCHEMATIC');p.restore()
        else:
            halo(p,cx,cy+r*0.5*sy,r*0.5,r*0.55,blend(acc,'#ffb35c',boost),40+90*thrust+60*boost)
            draw_ship(p,self.kind(values),cx,cy,r*0.64,sx,sy,rim,lean=self.shown_bank/60,thrust=thrust,boost=boost,t=t,
                      damage=0 if hull is None else clamp((100-hull)/100))
        self.left(p,QRectF(u*0.7,u*0.7,side,h-foot-u*1.2),u,values,acc);self.right(p,QRectF(w-side-u*0.7,u*0.7,side,h-foot-u*1.2),u,values,v)
        text(p,QRectF(8,h-foot-2,w-16,foot),f'Heading is live. Climb ≈ {signed(self.shown_climb,'°')} and bank ≈ {signed(self.shown_bank,'°')} are estimates (the game sends no pitch or roll).',11,COLORS['muted'])

    def ambient(self):return 34 if self.view is not None and self.view.fresh else 0

    def horizon(self,p,cx,cy,ring,acc):
        """Estimated horizon inside the ring: tilts with bank, slides with climb."""
        p.save();clip=QPainterPath();clip.addEllipse(QPointF(cx,cy),ring,ring);p.setClipPath(clip);p.translate(cx,cy);p.rotate(-self.shown_bank)
        off=max(-ring,min(ring,self.shown_climb/45*ring));sky=QLinearGradient(0,off-ring*1.4,0,off);a=QColor(acc);a.setAlpha(0);sky.setColorAt(0,a);a.setAlpha(46);sky.setColorAt(1,a)
        p.fillRect(QRectF(-ring*1.5,off-ring*2.6,ring*3,ring*2.6),sky);p.setPen(QPen(color(acc.name(),95),1.4));p.drawLine(QPointF(-ring*1.5,off),QPointF(ring*1.5,off));p.restore()

    def compass(self,p,cx,cy,ring,u,heading,acc):
        p.setPen(QPen(color(acc.name(),70),1.4));p.setBrush(NO_BRUSH);p.drawEllipse(QPointF(cx,cy),ring,ring)
        if heading is None:return
        for deg in range(0,360,10):
            ang=math.radians(deg-heading-90);major=deg%30==0;inner=ring*(0.92 if major else 0.955);ca,sa=math.cos(ang),math.sin(ang);top=clamp((-sa-0.2)/0.8)   # Brighter towards the nose.
            p.setPen(QPen(blend(COLORS['border'],COLORS['text'],(0.45 if major else 0.15)+0.55*top),2 if major else 1.2));p.drawLine(QPointF(cx+ca*inner,cy+sa*inner),QPointF(cx+ca*ring,cy+sa*ring))
            if deg%90==0 and (sa>-0.8 or abs(ca)>0.4):text(p,QRectF(cx+ca*(ring+u*0.75)-u,cy+sa*(ring+u*0.75)-u*0.7,u*2,u*1.4),'NESW'[deg//90],u*0.95,COLORS['text'],bold=True)
        pill=QRectF(cx-u*2.1,cy-ring-u*0.85,u*4.2,u*1.7);p.setBrush(QColor('#1c1c27'));p.setPen(QPen(acc,1.4));p.drawRoundedRect(pill,u*0.5,u*0.5)
        text(p,pill,f'{round(heading)%360:03d}°',u*1.15,acc.lighter(115).name(),bold=True)

    def shields(self,p,cx,cy,r,combat,hit):
        """Front, back, left and right arcs, or one ring for a bubble."""
        faces=self.shown_faces;spans={4:((45,90),(225,90),(135,90),(-45,90)),2:((0,180),(180,180)),1:((0,360),)}.get(len(faces),())
        for i,(value,(start,span)) in enumerate(zip(faces,spans)):
            col=fall_color(value);width=max(4.0,r*0.07);gap=0 if span==360 else 5;arc(p,cx,cy,r*1.02,start+gap,span-2*gap,color(col.name(),38),width,False)
            low=combat and value<35;col.setAlpha(255 if hit else int(190+50*math.sin(self.t*7)) if low else 225);full=(span-2*gap)*clamp(value/100)
            if full>0.5:arc(p,cx,cy,r*1.02,start+span/2-full/2,full,col,width)   # Shrinks towards the middle of its side.
            since=self.now-self.struck.get(i,-99)
            if 0<=since<FLASH_S and not self.still:
                k=since/FLASH_S;arc(p,cx,cy,r*(1.02+0.16*k),start+gap,span-2*gap,color('#ffffff',210*(1-k)**2),width*(1-0.6*k))

    def solid_ship(self,p,cx,cy,ring,colour,combat,hit):
        side=ring*1.9;project=self.hologram.draw(p,QRectF(cx-side/2,cy-side/2,side,side),self.now,self.shown_bank*TILT,self.shown_climb*TILT,colour)
        if project is None:return
        centre,radius=shield_ring(self.hologram.shown);faces=self.shown_faces;p.setBrush(NO_BRUSH)
        def piece(first,span,col,width,grow=1.0):
            points=[project(q) for q in arc_points(centre,radius*grow,first,span)]
            p.setPen(QPen(col,width,Qt.PenStyle.SolidLine,Qt.PenCapStyle.FlatCap,Qt.PenJoinStyle.RoundJoin));p.drawPolyline(points)
        for i,(value,(first,span)) in enumerate(zip(faces,SPANS.get(len(faces),()))):
            col=fall_color(value);width=max(4.0,ring*0.05);gap=0 if span==360 else 5;piece(first+gap,span-2*gap,color(col.name(),45),width)
            low=combat and value<35;col.setAlpha(255 if hit else int(190+50*math.sin(self.t*7)) if low else 225);full=(span-2*gap)*clamp(value/100)
            if full>0.5:piece(first+span/2-full/2,full,col,width)   # Shrinks towards the middle of its side.
            since=self.now-self.struck.get(i,-99)
            if 0<=since<FLASH_S and not self.still:
                k=since/FLASH_S;piece(first+gap,span-2*gap,color('#ffffff',210*(1-k)**2),width*(1-0.6*k),1+0.12*k)

    def left(self,p,box,u,values,acc):
        speed=self.follow('speed',values.get('speed_raw'));low=box.width();rows=[]
        if 'altitude_raw' in values:rows.append(('ALTITUDE',f"{self.follow('altitude',values['altitude_raw']):,.0f} m"))
        if 'vertical_speed_indicator_raw' in values:rows.append(('CLIMB / SINK',signed(self.follow('vertical',values['vertical_speed_indicator_raw']),' m/s')))
        big=u*2.3;tall=u*1.4+big*1.15+len(rows)*u*2.7+u*0.8;area=QRectF(box.x(),box.y(),low,min(box.height(),tall));card(p,area);x=area.x()+u*0.8;wide=low-u*1.6
        text(p,QRectF(x,area.y()+u*0.5,wide,u*1.2),'SPEED',u*0.8,COLORS['muted'],LEFT)
        text(p,QRectF(x,area.y()+u*1.5,wide,big*1.2),'—' if speed is None else f'{speed:,.0f} m/s',big,acc.lighter(112).name(),LEFT,True);y=area.y()+u*1.6+big*1.2
        for label,value in rows:
            if y+u*2.4>area.bottom()+1:break
            text(p,QRectF(x,y,wide,u*1.1),label,u*0.8,COLORS['muted'],LEFT);text(p,QRectF(x,y+u*1.05,wide,u*1.5),value,u*1.25,COLORS['text'],LEFT,True);y+=u*2.7
        self.chips(p,QRectF(box.x(),area.bottom()+u*0.5,low,box.bottom()-area.bottom()-u*0.5),u,values)

    def right(self,p,box,u,values,v):
        mode={'NAVIGATION':'NAV','SCM':'SCM','STEALTH':'Stealth'}.get(values.get('master_mode','').replace('VEHICLE_MASTER_MODE_',''),'—')
        info=mode+' mode' if mode!='—' else 'Mode —'
        if 'qt_state' in values:info+='  ·  Quantum '+values['qt_state']
        tall=u*10.6;area=QRectF(box.x(),box.y(),box.width(),min(box.height(),tall));card(p,area);x=area.x()+u*0.8;wide=area.width()-u*1.6
        text(p,QRectF(x,area.y()+u*0.5,wide,u*1.7),(v.ship or '—').replace('_',' '),u*1.35,COLORS['text'],LEFT,True);text(p,QRectF(x,area.y()+u*2.2,wide,u*1.3),info,u*0.95,COLORS['muted'],LEFT)
        y=area.y()+u*4.1
        for key,label in (('hull_pct','Hull'),('shield_pct','Shields')):
            value=values.get(key);shown=self.follow(key,value,settle=0.35)
            if y+u*2.6>area.bottom()+1:break
            col=COLORS['muted'] if value is None else '#7fb8ff' if key=='shield_pct' and value>=35 else fall_color(shown).name()
            text(p,QRectF(x,y,wide,u*1.3),label,u,COLORS['muted'],LEFT);text(p,QRectF(x,y-u*0.2,wide,u*1.5),'—' if value is None else f'{value:.0f}%',u*1.4,col,RIGHT,True)
            bar(p,QRectF(x,y+u*1.55,wide,u*0.6),None if shown is None else shown/100,col);y+=u*3.1

    def chips(self,p,box,u,values):
        chips=[(label,'critical') for key,label in (('missile','MISSILE'),('hit','HIT'),('proximity','PROXIMITY')) if self.lit(values,key)]
        gear=values.get('landing_gear','')
        if gear:chips.append(('Gear '+{'DEPLOYED':'down','DEPLOYING':'moving','RETRACTING':'moving','RETRACTED':'up'}.get(gear.rsplit('_',1)[-1],'—'),'minor' if gear.endswith(('DEPLOYING','RETRACTING')) else 'ok'))
        if values.get('door_open_state')=='DOOR_OPEN_STATE_OPENED':chips.append(('Doors open','minor'))
        if values.get('boost_engaged') is True:chips.append(('Boost','minor'))
        if 'vehicle_lights_enabled' in values:chips.append(('Lights on' if values['vehicle_lights_enabled'] else 'Lights off','ok'))
        x,y,tall=box.x(),box.y(),u*1.65
        for label,sev in chips:
            fw=min(box.width(),len(label)*u*0.62+u*1.4)
            if x+fw>box.right()+1:x=box.x();y+=tall+u*0.4
            if y+tall>box.bottom()+1:break   # Warnings come first, so only calm chips are ever left out.
            pulse=0.5+0.5*math.sin(self.t*8) if sev=='critical' and not self.still else 0.5;rect=QRectF(x,y,fw,tall)
            p.setBrush(color(sev,34 if sev=='ok' else 60+60*pulse));p.setPen(QPen(color(sev,120 if sev=='ok' else 255),1.2));p.drawRoundedRect(rect,tall/2,tall/2)
            text(p,rect,label,u*0.92,COLORS['text'],bold=sev=='critical');x+=fw+u*0.4

    @staticmethod
    def lit(values,key):
        state=values.get('warning_'+key)
        return isinstance(state,str) and ('_MAJOR_' in state or '_MINOR_' in state)

    def effect(self,p,activity,cx,cy,r,acc):
        """What the ship is doing, drawn in front of the nose."""
        t=self.t;nose=QPointF(cx,cy-r*0.62)
        if self.beam is not None and activity in ('mining','salvage'):acc=QColor(self.beam)
        if activity=='mining':   # Pulsing beam from the nose into a rock, with sparks.
            hot=0.7+0.3*math.sin(t*14);rock=QPointF(cx,cy-r*0.98)
            for width,alpha in ((r*0.11,45),(r*0.05,190),(r*0.018,255)):
                pen=QPen(color('#ffffff' if width<r*0.03 else acc.name(),alpha),max(1,width*hot));pen.setCapStyle(Qt.PenCapStyle.RoundCap);p.setPen(pen);p.drawLine(nose,rock)
            halo(p,rock.x(),rock.y(),r*0.24,r*0.24,acc,170*hot);p.setBrush(QColor('#6b5a4a'));p.setPen(QPen(acc,1.5))
            p.drawPolygon([QPointF(rock.x()+math.cos(a)*r*0.12*k,rock.y()-r*0.03+math.sin(a)*r*0.09*k) for a,k in ((0,1),(0.9,1.1),(1.8,0.9),(2.7,1.1),(3.6,0.95),(4.5,1.1),(5.4,0.9))])
            for i in range(7):
                d=(t*1.3+i/7)%1;a=i*2.4;p.setPen(QPen(color(acc.name(),230*(1-d)),2));x,y=rock.x()+math.cos(a)*r*0.3*d,rock.y()+math.sin(a)*r*0.22*d;p.drawLine(QPointF(x,y),QPointF(x+math.cos(a)*3,y+math.sin(a)*3))
        elif activity=='salvage':   # Two beams sweeping a hull panel.
            sweep=math.sin(t*2)*r*0.25
            for width,alpha in ((r*0.07,45),(r*0.022,210)):
                p.setPen(QPen(color(acc.name(),alpha),width))
                for dx in (-r*0.12,r*0.12):p.drawLine(QPointF(cx+dx,cy-r*0.5),QPointF(cx+sweep+dx,cy-r*0.96))
            halo(p,cx+sweep,cy-r*0.96,r*0.26,r*0.1,acc,150)
        elif activity=='scanning':   # Expanding pings.
            for i in range(3):phase=(t*0.45+i/3)%1;arc(p,cx,cy,max(1,r*1.2*(1-(1-phase)**2)),0,360,color(acc.name(),190*(1-phase)**1.5),2,False)
        elif activity=='combat':   # Reticle ahead of the nose: a slow turning ring around fixed marks.
            c=color(acc.name(),215);ry=cy-r*0.86;s=r*0.115*(1+0.05*math.sin(t*5))
            for i in range(3):arc(p,cx,ry,s*1.25,i*120+t*50,70,c,1.8)
            p.setPen(QPen(c,1.8))
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):p.drawLine(QPointF(cx+dx*s*0.45,ry+dy*s*0.45),QPointF(cx+dx*s*0.95,ry+dy*s*0.95))
            p.setBrush(c);p.setPen(NO_PEN);p.drawEllipse(QPointF(cx,ry),1.6,1.6)
        elif activity in ('landing','landed','hangar'):   # Pad corners; chevrons run down to it while the gear is down in flight.
            s=r*0.76;k=s*0.28;p.setPen(QPen(color(acc.name(),190),2.4))
            for a in (-1,1):
                for b in (-1,1):p.drawPolyline([QPointF(cx+a*s,cy+b*(s-k)),QPointF(cx+a*s,cy+b*s),QPointF(cx+a*(s-k),cy+b*s)])
            if activity=='landing':
                for i in range(4):
                    d=(t*0.55+i/4)%1;pen=QPen(color(acc.name(),230*math.sin(math.pi*d)),3);pen.setCapStyle(Qt.PenCapStyle.RoundCap);p.setPen(pen)
                    for sign in (-1,1):x=cx+sign*s*0.86;y=cy-s*0.6+s*1.2*ease_in_out(d);wing=r*0.07;p.drawPolyline([QPointF(x-wing,y-wing),QPointF(x,y),QPointF(x+wing,y-wing)])
        elif activity=='refuel':
            pen=QPen(acc,max(2,r*0.03),Qt.PenStyle.DashLine);pen.setDashOffset(-t*9);p.setPen(pen);p.drawLine(nose,QPointF(cx,cy-r*1.1));halo(p,nose.x(),nose.y(),r*0.16,r*0.16,acc,130)


class QuantumView(Display):
    """Spool and calibration rings while aligning; a tunnel the ship stretches into while traveling; a flash on exit."""
    def __init__(self,parent=None):
        super().__init__(parent);self.phase=None;self.start_km=None;self.exit_at=None;self.warp=0.0

    def set_view(self,view,t):
        phase=quantum_phase(view.values) if view and view.fresh else None
        if self.phase=='traveling' and phase!='traveling':self.exit_at=t
        km=view.values.get('qt_remaining_km') if view else None
        if phase=='traveling' and isinstance(km,(int,float)):self.start_km=km if self.start_km is None else max(self.start_km,km)
        elif phase!='traveling':self.start_km=None
        self.phase=phase;super().set_view(view,t);self.warp=self.follow('warp',1.0 if phase=='traveling' else 0.0,settle=1.1)

    def accent(self):return QColor(ACCENT['quantum'])
    def ambient(self):return 30+60*round((self.warp or 0.0)*8)/8 if self.view is not None and self.view.fresh else 0

    def tunnel(self,p,w,h,cx,cy,acc,power):
        """Streaks fly out of the vanishing point and rings expand with them; `power` grows as the jump starts."""
        t=self.t;far=math.hypot(w,h)*0.58
        for i in range(6):
            d=(t*0.42+i/6)%1;arc(p,cx,cy,max(1,far*d**2.2),0,360,color(acc.name(),120*math.sin(math.pi*d)*power),1+2.5*d,False)
        for i in range(84):
            ang=i*2.399963;speed=0.65+0.5*((i*0.754878)%1);d=(t*speed+(i*0.569840)%1)%1;near=d**2.0;out=min(1.25,(d+0.05+0.09*power)**2.0)
            c=QColor(('#e9e2ff',acc.name(),'#8fc7ff')[i%3]);c.setAlpha(int(235*min(1,d*2.2)*power*(1-max(0,d-0.85)/0.15)));pen=QPen(c,0.8+2.6*d);pen.setCapStyle(Qt.PenCapStyle.RoundCap);p.setPen(pen)
            ca,sa=math.cos(ang),math.sin(ang);p.drawLine(QPointF(cx+ca*far*near,cy+sa*far*near),QPointF(cx+ca*far*out,cy+sa*far*out))

    def draw(self,p):
        v=self.view
        if v is None or not v.fresh:return self.waiting(p,'Waiting for game telemetry…\nConnect it in Operations.')
        values=v.values;w,h=self.width(),self.height();u=self.unit();cx,cy=w/2,h*0.48;r=min(w*0.3,h*0.29,max(24.0,(cy-u*2.6)/1.36));acc=QColor(ACCENT['quantum']);t=self.t
        kind=self.kind(values);phase=self.phase;dest=values.get('qt_destination');warp=self.warp or 0.0;side=max(u*7.5,min(u*15,w*0.25));to=f' → {dest}' if dest else ''
        if warp>0.02 and not self.still:self.tunnel(p,w,h,cx,cy,acc,warp)
        elif phase=='traveling':
            for i in range(1,5):arc(p,cx,cy,r*0.55*i,0,360,color(acc.name(),90-15*i),1.5,False)
        exiting=self.exit_at is not None and not self.still and 0<=self.now-self.exit_at<1.2;k=(self.now-self.exit_at)/1.2 if exiting else 1.0
        if exiting:arc(p,cx,cy,r*(0.3+2.4*(1-(1-k)**3)),0,360,color('#ffffff',220*(1-k)**2),2+r*0.08*(1-k));halo(p,cx,cy,r*2*(1-k)+1,r*1.3*(1-k)+1,'#ffffff',210*(1-k)**1.5)
        spool=(self.follow('spool',values.get('qt_spool_pct',0)) or 0)/100;cal=(self.follow('cal',values.get('qt_calibration_pct',0)) or 0)/100
        def reading(left,label,value,col=COLORS['text']):
            box=QRectF(u*0.7 if left else w-side-u*0.7,h*0.5-u*2.3,side,u*4.6);card(p,box);text(p,box.adjusted(u*0.6,u*0.4,-u*0.6,-u*3),label,u*0.85,COLORS['muted']);text(p,box.adjusted(u*0.6,u*1.5,-u*0.6,-u*0.4),value,u*2.1,col,bold=True)
        title=None;colr=COLORS['text']
        if phase=='traveling':
            km=values.get('qt_remaining_km');title,colr='QUANTUM TRAVEL'+to,'#e9e2ff';reading(True,'TIME LEFT',eta_text(values.get('qt_eta_s')));shown=self.follow('km',km if isinstance(km,(int,float)) else None,settle=0.8);reading(False,'DISTANCE LEFT',distance_text(shown))
            if self.start_km and shown is not None:
                done=clamp(1-shown/self.start_km);rail=QRectF(w*0.12,h-u*1.5,w*0.76,u*0.5);bar(p,rail,done,ACCENT['quantum']);halo(p,rail.x()+rail.width()*done,rail.center().y(),u*1.1,u*1.1,'#ffffff',190)
        elif phase in ('spooling','calibrating'):
            title,colr=('Spooling' if phase=='spooling' else 'Calibrating')+to,'#e9e2ff'
            for radius,fraction,col in ((r*1.3,spool,'#b59bff'),(r*1.08,cal,'#7fe3e0')):
                arc(p,cx,cy,radius,0,360,color(col,30),r*0.085,False)
                if fraction>0.003:
                    arc(p,cx,cy,radius,90,-360*fraction,QColor(col),r*0.085);a=math.radians(90-360*fraction);halo(p,cx+math.cos(a)*radius,cy-math.sin(a)*radius,r*0.16,r*0.16,'#ffffff',200)
            halo(p,cx,cy,r*0.95,r*0.95,acc,50+130*spool*(0.85+0.15*math.sin(t*6)))
            if not self.still:   # Sparks drawn in faster as the drive winds up.
                for i in range(18):d=1-(t*(0.25+0.55*spool)+i/18)%1;a=i*2.4+t*0.4;p.setBrush(color('#e9e2ff',200*(1-d)*spool));p.setPen(NO_PEN);p.drawEllipse(QPointF(cx+math.cos(a)*r*d,cy+math.sin(a)*r*d),1.8,1.8)
            reading(True,'SPOOL',f"{values.get('qt_spool_pct',0):.0f}%",'#b59bff');reading(False,'CALIBRATION',f"{values.get('qt_calibration_pct',0):.0f}%",'#7fe3e0')
        else:
            title={'cooldown':'Quantum drive cooling down','idle':'Quantum drive ready','off':'Quantum drive off'}.get(phase,'No quantum drive reported')
            if exiting:title='Arrived'+(f' at {dest}' if dest else '')
            ready=phase=='idle'
            for i in range(3):arc(p,cx,cy,r*1.15,i*120+(t*14 if ready else 0),84,color(acc.name(),150 if ready else 60),2.5,ready)
            fuel=values.get('quantum_fuel_pct')
            if fuel is not None:bar(p,QRectF(w*0.25,h-u*2.3,w*0.5,u*1.4),self.follow('fuel',fuel)/100,ACCENT['quantum'],f'Quantum fuel {fuel:.0f}%')
        slim=mix(1.0,0.74,warp);long=mix(1.0,1.5+0.04*math.sin(t*12),warp);halo(p,cx,cy+r*0.35,r*(0.4+0.25*warp),r*(0.45+0.7*warp),acc,60+130*warp)
        draw_ship(p,kind,cx,cy,r*0.46,slim,long,blend(acc,'#ffffff',0.7*warp),thrust=clamp(0.25*spool+warp) if phase in ('spooling','calibrating','traveling') else 0.0,boost=0.0,t=t,bright=0.75*warp)
        plate=QRectF(w*0.5-min(w*0.46,u*17),u*0.4,min(w*0.92,u*34),u*1.9)
        if phase=='traveling':p.setBrush(color('#17171e',150));p.setPen(NO_PEN);p.drawRoundedRect(QRectF(cx-u*12,plate.y(),u*24,plate.height()),u*0.9,u*0.9)   # Keeps the title clear of the streaks.
        text(p,plate,title,u*1.4,colr,bold=True)


class BodyView(Display):
    """An original suited figure tinted by overall health, a heartbeat trace at the reported rate and condition tags
    pointing at the matching part of the body. Telemetry has overall health only; injuries per limb come from the game log."""
    AREAS={'head':(0,-0.78),'chest':(0,-0.38),'heart':(0.08,-0.36),'stomach':(0,-0.1),'body':(0,-0.25),
           'torso':(0,-0.3),'left arm':(0.32,-0.2),'right arm':(-0.32,-0.2),'left leg':(0.13,0.55),'right leg':(-0.13,0.55)}   # the figure faces you
    LIMBS=(((-.21,-.5),(-.33,-.14),.12),((-.33,-.14),(-.36,.18),.095),((.21,-.5),(.33,-.14),.12),((.33,-.14),(.36,.18),.095),
           ((-.095,.04),(-.13,.47),.16),((-.13,.47),(-.135,.9),.12),((.095,.04),(.13,.47),.16),((.13,.47),(.135,.9),.12))

    def __init__(self,parent=None):super().__init__(parent);self.beat=0.0;self.outline=(None,None)

    def set_view(self,view,t):
        super().set_view(view,t);heart=view.values.get('actor_heart_rate_raw') if view else None   # Beats are counted up, so a new rate never makes the trace jump.
        if isinstance(heart,(int,float)) and heart>0 and not self.still:self.beat=(self.beat+self.dt*min(heart,300)/60)%1000

    def figure(self,s):
        """Body outline from capsules and a tapered torso, joined into one shape."""
        shape=QPainterPath()
        for (ax,ay),(bx,by),width in self.LIMBS:
            length=math.hypot(bx-ax,by-ay);angle=math.degrees(math.atan2(by-ay,bx-ax));part=QPainterPath();part.addRoundedRect(QRectF(-width/2*s,-width/2*s,(length+width)*s,width*s),width/2*s,width/2*s)
            shape=shape.united(self.turned(part,ax*s,ay*s,angle))
        torso=QPainterPath(QPointF(-.27*s,-.52*s));torso.cubicTo(QPointF(-.2*s,-.62*s),QPointF(.2*s,-.62*s),QPointF(.27*s,-.52*s));torso.cubicTo(QPointF(.24*s,-.25*s),QPointF(.15*s,-.15*s),QPointF(.175*s,.08*s))
        torso.lineTo(QPointF(-.175*s,.08*s));torso.cubicTo(QPointF(-.15*s,-.15*s),QPointF(-.24*s,-.25*s),QPointF(-.27*s,-.52*s));shape=shape.united(torso)
        head=QPainterPath();head.addEllipse(QPointF(0,-.78*s),.125*s,.15*s);neck=QPainterPath();neck.addRect(QRectF(-.05*s,-.68*s,.1*s,.12*s));return shape.united(neck).united(head)

    @staticmethod
    def turned(path,x,y,angle):
        return QTransform().translate(x,y).rotate(angle).map(path)

    def draw(self,p):
        v=self.view
        if v is None or not v.fresh:return self.waiting(p,'Waiting for game telemetry…\nConnect it in Operations.')
        values=v.values;w,h=self.width(),self.height();u=self.unit();foot=u*1.25;fx,fy=w*0.25,(h-foot)*0.49;s=min(w*0.45,(h-foot)*0.5);t=self.t
        conds=sorted(v.conditions,key=lambda c:-SEVERITY.index(c.severity));sev=SEVERITY[worst(conds)];health=pct(values,'health');dead=v.life=='dead';shown=self.follow('health',health)
        tint=QColor(COLORS['muted']) if dead else QColor(SEV_COLOR['ok']) if shown is None else fall_color(shown,75,50,25)
        pulse=0.5+0.5*math.sin(t*(6 if sev in ('serious','critical') else 1.8));halo(p,fx,fy,s*0.95,s*1.1,tint,45+(35*pulse if sev!='ok' else 0))
        key=round(s,1)
        if self.outline[0]!=key:self.outline=(key,self.figure(s))
        body=self.outline[1];heart=values.get('actor_heart_rate_raw');beating=isinstance(heart,(int,float)) and heart>0 and not dead
        p.save();p.translate(fx,fy);lying=self.follow('lying',1.0 if v.life=='downed' else 0.0,settle=0.9);p.rotate(80*lying)
        fill=QLinearGradient(0,-s,0,s);fill.setColorAt(0,color(tint.name(),120));fill.setColorAt(1,color(tint.name(),45));p.setBrush(fill);p.setPen(QPen(tint,1.8));p.drawPath(body)
        p.setBrush(color('#17171d',170));p.setPen(QPen(color(tint.name(),170),1.2));p.drawRoundedRect(QRectF(-.085*s,-.84*s,.17*s,.1*s),.05*s,.05*s)   # Visor.
        if not self.still and not dead:   # Scan line passing down the figure.
            y=(-1+2*((t*0.28)%1))*s;p.setClipPath(body);g=QLinearGradient(0,y-s*0.22,0,y);g.setColorAt(0,color('#ffffff',0));g.setColorAt(1,color('#ffffff',80));p.fillRect(QRectF(-s,y-s*0.22,s*2,s*0.22),g);p.setClipping(False)
        if beating:k=max(0.0,1-(self.beat%1)*2.4);halo(p,.07*s,-.38*s,.16*s*(0.7+0.3*k),.16*s*(0.7+0.3*k),SEV_COLOR['critical'],60+190*k)
        for part,severity,_ in v.injuries:   # the hurt part glows
            if part in self.AREAS:ax,ay=self.AREAS[part];halo(p,ax*s,ay*s,.17*s,.17*s,SEV_COLOR[INJURY_LEVEL.get(severity,'serious')],130+90*pulse)
        p.restore()
        # Condition tags with leader lines to the area they concern.
        tx=w*0.5;wide=w-tx-u*0.8;y=u*0.6;row=u*1.95
        text(p,QRectF(tx,y,wide,u*2.2),'Health '+('—' if health is None else f'{health:.0f}%'),u*1.8,tint.name(),LEFT,True);y+=u*2.4
        if shown is not None:bar(p,QRectF(tx,y,wide,u*0.5),shown/100,tint.name())
        y+=u*1.0;rows=self.vitals(values,heart);columns=3 if wide>u*24 else 2;need=math.ceil(len(rows)/columns)*u*2.35;room=max(1,int((h-foot-y-min(need,u*4.7))/(row+u*0.25)))
        pair=2 if len(conds)>room and wide>u*30 else 1;tw=(wide-(pair-1)*u*0.4)/pair;start=y
        for i,c in enumerate(conds[:room*pair]):   # Worst first; a second column when one is not enough.
            x=tx+(i//room)*(tw+u*0.4);y=start+(i%room)*(row+u*0.25);ax,ay=self.AREAS.get(c.area,(0,0));mid=y+row/2
            if v.life!='downed' and i<room:
                line=color(c.severity,130);p.setPen(QPen(line,1.2));p.setBrush(NO_BRUSH);path=QPainterPath(QPointF(fx+ax*s,fy+ay*s));path.cubicTo(QPointF(mix(fx,tx,0.6),fy+ay*s),QPointF(mix(fx,tx,0.6),mid),QPointF(tx-4,mid));p.drawPath(path)
                p.setBrush(color(c.severity));p.setPen(NO_PEN);p.drawEllipse(QPointF(fx+ax*s,fy+ay*s),2.6,2.6)
            rect=QRectF(x,y,tw,row);p.setBrush(color(c.severity,45+(25*pulse if c.severity=='critical' else 0)));p.setPen(QPen(color(c.severity,190),1.2));p.drawRoundedRect(rect,row*0.3,row*0.3)
            text(p,rect.adjusted(u*0.7,0,-tw*0.55,0),c.label,u*1.05,COLORS['text'],LEFT,True);text(p,rect.adjusted(tw*0.46,0,-u*0.7,0),f'{c.detail} · {c.severity}',u*0.9,SEV_COLOR[c.severity],RIGHT)
        y=start+min(room,len(conds))*(row+u*0.25);left=len(conds)-room*pair
        if left>0:text(p,QRectF(tx,u*0.6,wide,u*2.2),f'+{left} more',u,COLORS['muted'],RIGHT)
        if not conds:text(p,QRectF(tx,y,wide,row),'No conditions reported',u*1.05,SEV_COLOR['ok'],LEFT);y+=row
        y+=u*0.3;cw=wide/columns
        for i,(label,value) in enumerate(rows):
            cell=QRectF(tx+(i%columns)*cw,y+(i//columns)*u*2.35,cw-u*0.5,u*2.3)
            if cell.bottom()>h-foot+2:break
            text(p,QRectF(cell.x(),cell.y(),cell.width(),u),label,u*0.8,COLORS['muted'],LEFT);text(p,QRectF(cell.x(),cell.y()+u*0.95,cell.width(),u*1.3),value,u*1.1,COLORS['text'],LEFT,True)
        if beating:self.trace(p,QRectF(u*0.7,h-foot-u*1.9,w*0.44,u*1.7))
        text(p,QRectF(8,h-foot-2,w-16,foot),'Injuries by body part come from the game log. Tag limits are Nexus\'s own.',11,COLORS['muted'])

    def vitals(self,values,heart):
        rows=[(label,f'{pct(values,gauge):.0f}%') for gauge,label in (('oxygen','Oxygen'),('hunger','Food'),('thirst','Water')) if pct(values,gauge) is not None]
        if isinstance(heart,(int,float)):rows.append(('Heart',f'{heart:.0f} bpm'))
        for key,label,fmt in (('actor_body_temperature_current','Body temp','{:.1f} °C'),('environment_temperature_raw','Outside','{:.0f} °C')):
            if isinstance(values.get(key),(int,float)):rows.append((label,fmt.format(values[key])))
        if 'environment_breathable' in values:rows.append(('Air','Breathable' if values['environment_breathable'] else 'Not breathable'))
        for key,label,fmt in (('actor_gravity_raw','Gravity','{:.2f} g'),('actor_pressure_raw','Pressure','{:.2f} atm')):
            if isinstance(values.get(key),(int,float)):rows.append((label,fmt.format(values[key])))
        return rows

    def trace(self,p,box):
        """Heart monitor: the line fades towards its old end and a bright dot leads it."""
        def lift(phase):
            return 0.12*math.sin(math.pi*(phase-0.02)/0.08) if 0.02<phase<0.1 else -0.12 if 0.13<phase<0.15 else 1-abs(phase-0.175)/0.025 if 0.15<phase<0.2 else -0.25 if 0.2<phase<0.225 else 0.22*math.sin(math.pi*(phase-0.32)/0.14) if 0.32<phase<0.46 else 0
        path=QPainterPath();n=150
        for i in range(n+1):
            pt=QPointF(box.x()+box.width()*i/n,box.bottom()-box.height()*0.25-lift((self.beat-3*(1-i/n))%1)*box.height()*0.7);path.lineTo(pt) if i else path.moveTo(pt)
        g=QLinearGradient(box.topLeft(),box.topRight());g.setColorAt(0,color('critical',0));g.setColorAt(1,color('critical',255));p.setPen(QPen(g,2));p.setBrush(NO_BRUSH);p.drawPath(path);halo(p,pt.x(),pt.y(),7,7,'#ffffff',220)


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

    def draw(self,p):
        v=self.view
        if v is None or not v.fresh:return self.waiting(p,'Waiting for game telemetry…\nConnect it in Operations.')
        values=v.values;w,h=self.width(),self.height();u=self.unit();pad=u*0.7;crime=v.crime;armistice=values.get('armistice_zone')
        sev='ok' if not crime else 'minor' if crime<=2 else 'critical';box=QRectF(pad,pad,max(u*14,w*0.3),u*5.2);card(p,box,sev,34)
        text(p,QRectF(box.x()+u*0.8,box.y()+u*0.5,box.width()-u*4.5,u*1.2),'CRIMESTAT',u*0.85,COLORS['muted'],LEFT)
        text(p,QRectF(box.right()-u*4,box.y()+u*0.4,u*3.2,u*2.9),'—' if crime is None else str(crime),u*2.6,SEV_COLOR[sev],RIGHT,True);d=(box.width()-u*1.6)/5;lit=self.follow('crime',crime or 0) or 0
        for i in range(5):
            on=clamp(lit-i);cell=QRectF(box.x()+u*0.8+d*i,box.bottom()-u*1.6,d-u*0.35,u*0.8);p.setPen(NO_PEN);p.setBrush(QColor('#17171d'));p.drawRoundedRect(cell,u*0.4,u*0.4)
            if on>0:p.setBrush(color(sev,255*on if sev!='critical' or self.still else (200+55*math.sin(self.t*5-i*0.6))*on));p.drawRoundedRect(cell,u*0.4,u*0.4)
        zone=QRectF(box.right()+pad,pad,w-box.right()-2*pad,u*5.2);card(p,zone);law=[]
        if armistice is not None:law.append('Armistice zone' if armistice else 'Outside armistice')
        if values.get('jurisdiction'):law.append(values['jurisdiction'])
        if values.get('location_names'):law.append(' › '.join(values['location_names'][-3:]))
        for i,line in enumerate(law or ['No location reported']):
            text(p,QRectF(zone.x()+u*0.8,zone.y()+u*0.4+i*u*1.5,zone.width()-u*1.6,u*1.45),line,u*(1.25 if not i else 1.05),(SEV_COLOR['ok'] if armistice else SEV_COLOR['minor']) if armistice is not None and not i else COLORS['text'],LEFT,not i)
        rows=perf_rows(values);top=box.bottom()+pad
        if not rows:
            return text(p,QRectF(pad,top,w-2*pad,h-top-pad),'Game performance needs the game\'s telemetry debug info.\nSet server.game.telemetry.debug.displayinfo in user.cfg (or the matching game telemetry option), then reconnect.',u,COLORS['muted'],CENTER|Qt.TextFlag.TextWordWrap)
        columns=5 if w>u*48 else 3;lines=math.ceil(len(rows)/columns);cw=(w-2*pad+u*0.4)/columns;tall=min(u*2.9,(h-top-pad-u*3)/lines) if h-top>u*8 else (h-top-pad)/lines;tall=max(u*2.1,tall)
        for i,(label,value,sev) in enumerate(rows):
            cell=QRectF(pad+(i%columns)*cw,top+(i//columns)*tall,cw-u*0.4,tall-u*0.4);card(p,cell,sev if sev!='ok' else None,30,6)
            text(p,QRectF(cell.x()+u*0.6,cell.y()+u*0.1,cell.width()-u*1.2,cell.height()*0.4),label,min(u*0.85,cell.height()*0.36),COLORS['muted'],LEFT)
            text(p,QRectF(cell.x()+u*0.6,cell.y()+cell.height()*0.4,cell.width()-u*1.2,cell.height()*0.56),value,min(u*1.3,cell.height()*0.5),SEV_COLOR[sev],LEFT,True)
        gy=top+lines*tall+u*0.2;gh=h-gy-pad;gw=(w-2*pad-u*0.8)/3
        if gh<u*2.6:return
        for i,(key,label) in enumerate((('perf_fps','FPS'),('net_ping_ms','Ping'),('server_fps','Server FPS'))):
            self.graph(p,QRectF(pad+i*(gw+u*0.4),gy,gw,gh),self.history[key],label,key)

    def graph(self,p,rect,items,label,key='graph'):
        card(p,rect,radius=6);text(p,rect.adjusted(8,4,-8,0),label+(f'  {items[-1]:.0f}' if items else ''),11,COLORS['muted'],Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop)
        if len(items)<2:return
        top=self.follow('top'+key,max(max(items),1)*1.1);path=QPainterPath();step=(rect.width()-12)/(items.maxlen-1);slide=0.0 if self.still or self.sampled is None else clamp((self.now-self.sampled)/0.5)
        p.save();p.setClipRect(rect.adjusted(5,18,-5,-4));right=rect.right()-6   # The newest point enters from the right and the line slides on.
        for i,value in enumerate(items):
            x=right-(len(items)-1-i+slide-1)*step;y=rect.bottom()-5-(rect.height()-26)*clamp(value/top);path.lineTo(x,y) if i else path.moveTo(x,y)
        area=QPainterPath(path);area.lineTo(x,rect.bottom());area.lineTo(right-(len(items)-2+slide)*step,rect.bottom());area.closeSubpath();g=QLinearGradient(rect.topLeft(),rect.bottomLeft());g.setColorAt(0,color('flight',90));g.setColorAt(1,color('flight',0))
        p.setPen(NO_PEN);p.setBrush(g);p.drawPath(area);p.setPen(QPen(QColor(ACCENT['flight']),1.8));p.setBrush(NO_BRUSH);p.drawPath(path);p.restore()


class SteadyLabel(QLabel):
    """One line whose words never move what is around it: always the same width in a layout, long words cut short with
    the whole text on hover. The connection status changes several times while Nexus starts."""
    def setText(self,text):
        super().setText(text);self.setToolTip(text)
    def sizeHint(self):return QSize(self.fontMetrics().averageCharWidth()*48,super().sizeHint().height())
    def minimumSizeHint(self):return QSize(self.fontMetrics().averageCharWidth()*12,super().minimumSizeHint().height())
    def paintEvent(self,_):
        p=QPainter(self);p.setPen(self.palette().color(self.foregroundRole()));box=self.contentsRect()
        p.drawText(box,int(self.alignment()),self.fontMetrics().elidedText(self.text(),Qt.TextElideMode.ElideRight,box.width()))


class ActivityBadge(QWidget):
    """Animated icon for what you are doing now."""
    def __init__(self,parent=None):
        super().__init__(parent);self.activity='offline';self.t=0.0;self.color=QColor(COLORS['muted']);self.setFixedSize(176,32)
    def set_activity(self,activity,t):
        self.activity=activity;goal=QColor(ACCENT.get(activity,COLORS['muted']));self.color=blend(self.color,goal,0.15) if t else goal;self.t=t;self.update()
    def paintEvent(self,_):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);acc=self.color;box=QRectF(1,1,self.width()-2,self.height()-2)
        p.setPen(NO_PEN);p.setBrush(QColor(COLORS['background']));p.drawRoundedRect(box,15,15)
        g=QLinearGradient(box.topLeft(),box.topRight());g.setColorAt(0,color(acc.name(),70));g.setColorAt(1,color(acc.name(),18));p.setBrush(g);p.setPen(QPen(color(acc.name(),170),1.2));p.drawRoundedRect(box,15,15)
        p.translate(3,-1);c=QPointF(17,17);t=self.t;a=self.activity;p.setPen(QPen(acc,2));p.setBrush(NO_BRUSH)
        if a=='quantum':
            for i in range(3):d=(t*0.9+i/3)%1;p.setPen(QPen(color(acc.name(),255*(1-d)),2));p.drawEllipse(c,2+10*d,2+10*d)
        elif a in ('on_foot','eva','downed','dead'):
            p.drawEllipse(QPointF(17,8),3,3);p.drawLine(QPointF(17,11),QPointF(17,21));step=4*math.sin(t*5) if a=='on_foot' else 0
            p.drawLine(QPointF(17,21),QPointF(13+step,28));p.drawLine(QPointF(17,21),QPointF(21-step,28));p.drawLine(QPointF(11,15),QPointF(23,15))
        elif a=='combat':
            s=7+0.8*math.sin(t*6);p.drawEllipse(c,s,s)
            for dx,dy in ((0,1),(0,-1),(1,0),(-1,0)):p.drawLine(QPointF(17+dx*5,17+dy*5),QPointF(17+dx*12,17+dy*12))
        elif a=='mining':p.drawLine(QPointF(8,26),QPointF(23,11));halo(p,25,9,8,8,acc,190+60*math.sin(t*9));p.drawEllipse(QPointF(25,9),3,3)
        elif a=='scanning':ang=t*3;p.drawEllipse(c,10,10);p.drawLine(c,QPointF(17+10*math.cos(ang),17+10*math.sin(ang)))
        elif a=='offline':p.drawEllipse(c,7,7)
        else:p.setBrush(acc);p.setPen(NO_PEN);p.drawPolygon(ship_path('spaceship',17,17+1.2*math.sin(t*2.2),11))
        text(p,QRectF(36,2,self.width()-52,self.height()-2),ACTIVITY_LABEL.get(a,a).upper(),14,acc.lighter(112).name(),LEFT,bold=True)
        p.end()


class LiveDisplaysPanel(QWidget):
    """The live displays as one widget: built into the Command deck and also shown in the pop-out window.
    Auto-switch moves to the tab that fits what you start doing; you can still pick any tab yourself, and it only
    moves again when your situation changes (situations.Follower keeps that steady). `mode` returns the window's display mode
    and whether motion is reduced. Repaints only while visible."""
    def __init__(self,state,parent=None,*,clock=time.monotonic,kb=None,fits=None,pop_out=None,mode=None,hud=None,banner=False):
        super().__init__(parent);self.mode=mode or (lambda:(AUTO,False));self.shown_mode=AUTO;self.still=False;self.source=state if callable(state) else (lambda:state);self.clock=clock;self.attitude=Attitude();self.attitude_at=None
        self.last=None   # (scene, ship class) last shown from a fresh frame
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(4);self.top=QWidget();top=QHBoxLayout(self.top);top.setContentsMargins(0,3,0,3);layout.addWidget(self.top);self.docked=False
        self.badge=ActivityBadge();top.addWidget(self.badge);self.banner=banner   # True below a banner that already says when there is no telemetry
        if banner:policy=self.badge.sizePolicy();policy.setRetainSizeWhenHidden(True);self.badge.setSizePolicy(policy)
        self.status=SteadyLabel('');self.status.setObjectName('quiet');top.addWidget(self.status,1)
        self.auto=QCheckBox('Auto-switch tabs');self.auto.setChecked(True)
        self.auto.setToolTip('Switch tabs with what you are doing: jump to the Quantum tab when you spool, Body when you leave your seat, Ship when you fly, mine, salvage or fight.');top.addWidget(self.auto)
        self.pop_out_button=None
        if pop_out is not None:
            self.pop_out_button=QPushButton('Pop out');self.pop_out_button.setToolTip('Open the live displays in their own window, for a second monitor (Ctrl+L).')
            self.pop_out_button.clicked.connect(pop_out);top.addWidget(self.pop_out_button)
        if hud is not None:
            self.hud_button=QPushButton('HUD');self.hud_button.setToolTip('On foot, flight and map screens with a missile warning, in their own window (Ctrl+H).')
            self.hud_button.clicked.connect(hud);top.addWidget(self.hud_button)
        self.tabs=ClickTabWidget();layout.addWidget(self.tabs,1)   # Mouse wheel scrolls the page, not the tabs.
        from .tool_fit_qt import ToolsView
        self.views={'ship':ShipView(),'quantum':QuantumView(),'body':BodyView(),'status':StatusView(),'tools':ToolsView(kb,fits)}
        for key in TABS:self.tabs.addTab(self.views[key],TAB_TITLES[key])
        self.fade=self.tabs.page_fade
        self.pacer=Pacer();self.timer=ticker(self,self.tick,FRAME_MS)

    def resizeEvent(self,event):
        super().resizeEvent(event);self.dock_top()

    def dock_top(self):
        """Put the badge and controls beside the tabs when there is room, else on their own row above them."""
        need=self.tabs.tabBar().sizeHint().width()+self.top.sizeHint().width()+120
        fits=self.width()>=need+(0 if self.docked else 24)   # The margin keeps it from flipping while you drag the edge.
        if fits==self.docked:return
        self.docked=fits
        if fits:self.layout().removeWidget(self.top);self.tabs.setCornerWidget(self.top)
        else:self.tabs.setCornerWidget(None);self.layout().insertWidget(0,self.top)
        self.top.show()

    def showEvent(self,event):
        self.timer.start();self.tick();super().showEvent(event)
    def hideEvent(self,event):
        self.timer.stop();super().hideEvent(event)

    def set_still(self,still):
        if still==self.still:return
        self.still=still;self.timer.setInterval(STILL_MS if still else self.pacer.interval)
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
        quiet=self.banner and not view.fresh;self.badge.setVisible(not quiet)
        self.status.setText('' if quiet else view.status if not view.fresh else '  ·  '.join(x for x in (view.ship and view.ship.replace('_',' '),'CrimeStat '+str(view.crime) if view.crime else None) if x))
        for key,widget in self.views.items():
            if key=='ship':widget.beam=self.views['tools'].beam();widget.set_view(view,now,self.attitude)
            elif widget.isVisible() or key in ('quantum','status','tools'):widget.set_view(view,now)   # These keep history or caches.
        if not still:
            # Beside the game: nothing to report needs only a slow sweep, and while you are in another window 30 frames do.
            floor=IDLE_MS if not view.fresh else 0 if self.window().isActiveWindow() else AWAY_MS
            pace=max(self.pacer.frame(self.tabs.currentWidget().cost),floor)
            if pace!=self.timer.interval():self.timer.setInterval(pace)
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
    return LiveDisplaysPanel(lambda:window.live_state,kb=getattr(window,'kb',None),fits=window_fits(window),mode=window_mode(window),pop_out=lambda:open_live_displays(window),hud=getattr(window,'open_hud',None),banner=True)


def open_live_displays(window):
    """Open (or raise) the pop-out Live displays window for the main window's LiveState."""
    dialog=getattr(window,'live_displays_window',None)
    if dialog is None:
        # The window's LiveState is replaced on each connect, so read it through the window every frame.
        dialog=LiveDisplaysWindow(lambda:window.live_state,window,kb=getattr(window,'kb',None),fits=window_fits(window),mode=window_mode(window))
        window.live_displays_window=dialog
    dialog.show();dialog.raise_();dialog.activateWindow()
    return dialog
