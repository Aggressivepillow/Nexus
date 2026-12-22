"""The living Nexus mark in the header: at a glance, is Nexus resting, listening, hearing you, thinking or speaking?

The movement is decoration drawn from the state alone; it does not measure sound. It draws nothing new while resting.
"""
import math
import time
from PySide6.QtCore import QPointF,Qt
from PySide6.QtGui import QPainter,QPainterPath,QPen
from PySide6.QtWidgets import QWidget
from .motion import Glides
from .motion_qt import still,ticker
from .paint_qt import NO_PEN,arc,blend,color,halo
from .theme import COLORS

# State: (words, colour in theme.COLORS, spin in turns per second, energy 0..1)
STATES={'rest':('Ready','muted',0.0,0.0),'listening':('Listening','accent',0.05,0.25),'hearing':('Hearing you','control',0.12,0.8),
        'thinking':('Thinking…','thinking',0.55,0.6),'speaking':('Speaking','ok',0.1,1.0)}
POLL_MS=150


class CoreMark(QWidget):
    """`source()` returns a key of STATES; `changed(words)` is called when it changes."""
    def __init__(self,source,changed=None,parent=None,*,clock=time.monotonic):
        super().__init__(parent);self.source=source;self.changed=changed;self.clock=clock;self.state='rest';self.glide=Glides(0.5);self.tint=color(COLORS['muted']);self.at=None;self.turn=0.0;self.energy=0.0;self.wave=0.0
        self.setFixedSize(48,48);self.setAccessibleName('Nexus state');self.setAccessibleDescription('Ready')
        self.poll=ticker(self,self.check,POLL_MS);self.poll.setTimerType(Qt.TimerType.CoarseTimer);self.timer=ticker(self,self.step)

    def recolour(self):self.tint=color(COLORS[STATES[self.state][1]]);self.update()
    def showEvent(self,event):self.poll.start();super().showEvent(event)
    def hideEvent(self,event):self.poll.stop();self.timer.stop();super().hideEvent(event)

    def check(self):
        state=self.source()
        if state not in STATES or state==self.state:return
        self.state=state;words=STATES[state][0];self.setAccessibleDescription(words)
        if self.changed:self.changed(words)
        if still():self.tint=color(COLORS[STATES[state][1]]);self.energy=STATES[state][3];self.update();return
        self.at=self.clock();self.timer.setInterval(33 if state=='listening' else 16);self.timer.start()   # Listening can last hours: half the frames.

    def step(self):
        now=self.clock();dt=max(0.0,min(0.1,now-(self.at or now)));self.at=now;_,col,spin,energy=STATES[self.state]
        self.energy=self.glide('energy',energy,dt);self.turn=(self.turn+self.glide('spin',spin,dt)*360*dt)%360;self.wave+=dt*(2+6*self.energy);self.tint=blend(self.tint,COLORS[col],1-math.exp(-dt*7))
        if still() or self.state=='rest' and self.energy<0.005:self.timer.stop()
        self.update()

    def paintEvent(self,_):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);c=24.0;e=self.energy;col=self.tint;name=col.name();breath=0.5+0.5*math.sin(self.wave)
        halo(p,c,c,23,23,col,50+110*e*(0.6+0.4*breath))
        for i in range(3):arc(p,c,c,20.5,self.turn+i*120,78,color(name,210),1.8,False)
        for i in range(2):arc(p,c,c,16.5,-self.turn*1.6+i*180+30,95,color(name,120),1.4,False)
        path=QPainterPath()   # Inner ring ripples with energy.
        for i in range(49):
            a=2*math.pi*i/48;r=9.5+e*2.4*math.sin(a*5+self.wave*1.7)*math.sin(a*2-self.wave);point=QPointF(c+math.cos(a)*r,c+math.sin(a)*r);path.lineTo(point) if i else path.moveTo(point)
        p.setBrush(color(name,40+50*e));p.setPen(QPen(col,1.6));p.drawPath(path)
        k=4.6+1.2*e*breath;p.setPen(NO_PEN);p.setBrush(blend(col,COLORS['title'],0.35+0.4*e));p.drawPolygon([QPointF(c,c-k*1.35),QPointF(c+k,c),QPointF(c,c+k*1.35),QPointF(c-k,c)]);p.end()
