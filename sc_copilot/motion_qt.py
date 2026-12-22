"""Shared movement for Nexus's widgets: cross-fades, hover glow, gliding tab underline and smooth page scrolling, plus the
player's motion choice. Everything here stops its timer when it is done, and does nothing when motion is reduced."""
import sys
import time
from PySide6.QtCore import QAbstractAnimation,QEasingCurve,QObject,QPointF,QRectF,Qt,QTimer,QVariantAnimation
from PySide6.QtGui import QColor,QLinearGradient,QPainter,QPen
from PySide6.QtWidgets import QApplication,QWidget
from .motion import ease_in_out,ease_out
from .theme import COLORS

MOTIONS=(('windows','Match Windows'),('full','Full'),('reduced','Reduced'))
FADE_S=0.32
CHROME={'still':False}   # Motion choice for hover, tabs and scrolling; set by Window.apply_display_controls.


def windows_animations():
    """False when "Animation effects" is off in Windows accessibility settings; True anywhere it cannot be read."""
    if sys.platform!='win32':return True
    import ctypes
    on=ctypes.c_int(1)
    ok=ctypes.windll.user32.SystemParametersInfoW(0x1042,0,ctypes.byref(on),0)   # SPI_GETCLIENTAREAANIMATION
    return bool(on.value) if ok else True


def reduced(motion):
    return motion=='reduced' or motion!='full' and not windows_animations()

def still():return CHROME['still']
def set_still(on):CHROME['still']=bool(on)


def ticker(parent,callback,ms=16):
    """A frame timer. Precise, because the default one may fire up to 5% early or late, which shows as stutter."""
    timer=QTimer(parent);timer.setTimerType(Qt.TimerType.PreciseTimer);timer.setInterval(ms);timer.timeout.connect(callback);return timer


def animation(parent,ms,step,curve=QEasingCurve.Type.OutCubic):
    a=QVariantAnimation(parent);a.setDuration(ms);a.setEasingCurve(curve);a.valueChanged.connect(step);return a


class Fade(QWidget):
    """Lies over a widget and fades a picture of its old contents away while a coloured line sweeps the top edge.
    Ignores the mouse, and its timer runs only during a fade."""
    def __init__(self,parent,*,clock=time.monotonic):
        super().__init__(parent);self.clock=clock;self.picture=None;self.color=QColor();self.started=0.0;self.k=1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.timer=ticker(self,self.step);self.setStyleSheet('background: transparent;');self.hide()

    def start(self,picture,rect,color):
        self.picture=picture;self.color=QColor(color);self.started=self.clock();self.k=0.0
        self.setGeometry(rect);self.show();self.raise_();self.timer.start()

    def step(self):
        self.k=(self.clock()-self.started)/FADE_S
        if not 0<=self.k<1:self.stop()
        else:self.update()

    def stop(self):
        self.timer.stop();self.hide();self.picture=None;self.k=1.0

    def hideEvent(self,event):
        self.timer.stop();super().hideEvent(event)

    def paintEvent(self,_):
        if self.picture is None:return
        p=QPainter(self);k=max(0.0,min(1.0,self.k))
        p.setOpacity(1-ease_in_out(k));p.drawPixmap(QPointF(-22*ease_out(k),0),self.picture)
        p.setOpacity((1-k)**0.7);x=self.width()*(1.35*ease_out(k)-0.35);line=QLinearGradient(x,0,x+self.width()*0.35,0)
        clear=QColor(self.color);clear.setAlpha(0);line.setColorAt(0,clear);line.setColorAt(0.75,self.color);line.setColorAt(1,clear)
        p.fillRect(QRectF(x,0,self.width()*0.35,2),line);p.end()


class HoverGlow(QWidget):
    """A soft lilac light that fades in and out over a button. One per button, made on the first hover and deleted with it."""
    def __init__(self,button):
        super().__init__(button);self.k=0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setStyleSheet('background: transparent;');self.anim=animation(self,150,self.step);self.hide()

    def step(self,k):
        self.k=float(k);self.setVisible(self.k>0.01);self.update()

    def aim(self,on):
        self.anim.stop();self.setGeometry(self.parentWidget().rect())
        if still():return self.step(1.0 if on else 0.0)
        self.anim.setDuration(130 if on else 240);self.anim.setStartValue(self.k);self.anim.setEndValue(1.0 if on else 0.0);self.anim.start()

    def paintEvent(self,_):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);fill=QColor(COLORS['accent']);edge=QColor(COLORS['accent'])
        fill.setAlpha(int(34*self.k));edge.setAlpha(int(150*self.k));p.setBrush(fill);p.setPen(QPen(edge,1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5,0.5,-0.5,-0.5),6,6);p.end()


def hover(button,on):
    """Light a button up or let it fade. Called by the window's event filter (wheel_guard.FormWheelGuard)."""
    glow=next((c for c in button.children() if isinstance(c,HoverGlow)),None)
    if glow is None:
        if not on:return
        glow=HoverGlow(button)
    glow.aim(on and button.isEnabled())


class Scroller(QObject):
    """Glides one scroll bar to where the wheel sent it. Wheel notches add up, so a fast spin travels far."""
    def __init__(self,bar):
        super().__init__(bar);self.bar=bar;self.goal=bar.value();self.anim=animation(self,190,lambda v:bar.setValue(round(v)))
        bar.sliderPressed.connect(self.anim.stop)

    def push(self,pixels):
        moving=self.anim.state()==QAbstractAnimation.State.Running
        self.goal=max(self.bar.minimum(),min(self.bar.maximum(),(self.goal if moving else self.bar.value())+pixels))
        self.anim.stop();self.anim.setStartValue(float(self.bar.value()));self.anim.setEndValue(float(self.goal));self.anim.start()


def scroll(bar,angle):
    """Scroll by one wheel event's angle (120 per notch), using the player's lines-per-notch setting."""
    pixels=round(-angle/120*QApplication.wheelScrollLines()*max(1,bar.singleStep()))
    glider=next((c for c in bar.children() if isinstance(c,Scroller)),None) or Scroller(bar)
    glider.push(pixels)
