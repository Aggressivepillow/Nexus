"""Short cross-fade between two displays, and the player's motion choice."""
import sys
import time
from PySide6.QtCore import QPointF,QRectF,Qt,QTimer
from PySide6.QtGui import QColor,QLinearGradient,QPainter
from PySide6.QtWidgets import QWidget

MOTIONS=(('windows','Match Windows'),('full','Full'),('reduced','Reduced'))
FADE_S=0.28


def windows_animations():
    """False when "Animation effects" is off in Windows accessibility settings; True anywhere it cannot be read."""
    if sys.platform!='win32':return True
    import ctypes
    on=ctypes.c_int(1)
    ok=ctypes.windll.user32.SystemParametersInfoW(0x1042,0,ctypes.byref(on),0)   # SPI_GETCLIENTAREAANIMATION
    return bool(on.value) if ok else True


def reduced(motion):
    return motion=='reduced' or motion!='full' and not windows_animations()


class Fade(QWidget):
    """Lies over a widget and fades a picture of its old contents away while a coloured line sweeps the top edge.
    Ignores the mouse, and its timer runs only during a fade."""
    def __init__(self,parent,*,clock=time.monotonic):
        super().__init__(parent);self.clock=clock;self.picture=None;self.color=QColor();self.started=0.0;self.k=1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.timer=QTimer(self);self.timer.setInterval(16);self.timer.timeout.connect(self.step)
        self.setStyleSheet('background: transparent;');self.hide()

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
        p=QPainter(self);k=max(0.0,min(1.0,self.k));out=(1-k)**2
        p.setOpacity(out);p.drawPixmap(QPointF(-28*(1-out),0),self.picture);p.setOpacity(1-k)
        x=self.width()*(1.3*k-0.3);line=QLinearGradient(x,0,x+self.width()*0.3,0)
        clear=QColor(self.color);clear.setAlpha(0);line.setColorAt(0,clear);line.setColorAt(0.7,self.color);line.setColorAt(1,clear)
        p.fillRect(QRectF(x,0,self.width()*0.3,3),line);p.end()
