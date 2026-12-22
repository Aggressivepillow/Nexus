"""Drawing kit for the live displays: text that fits its box, cards, gauges, the starfield and Nexus's own ship art.

All art is original and drawn from simple shapes; nothing is read from the game's files.
"""
import math
import time
from functools import lru_cache
from PySide6.QtCore import QPointF,QRectF,Qt
from PySide6.QtGui import QColor,QFont,QFontMetricsF,QLinearGradient,QPainter,QPainterPath,QPen,QPixmap,QPolygonF,QRadialGradient
from PySide6.QtWidgets import QWidget
from .motion import Glides,clamp,mix
from .theme import SCREEN as COLORS      # a cockpit screen: dark in the light look too

# What happens has the same colour in every theme.
SEV_COLOR={'ok':COLORS['ok'],'minor':COLORS['caution'],'serious':'#ffa36b','critical':COLORS['critical']}
ACCENT={'offline':COLORS['muted'],'flight':'#8fc7ff','combat':'#ff7a7a','mining':'#ffc46b','salvage':'#9be29b',
        'scanning':'#7fe3e0','refuel':'#c6b1e4','quantum':'#b59bff','on_foot':'#9fd5ad','eva':'#9fd5ad',
        'downed':COLORS['critical'],'dead':COLORS['critical'],'landing':'#ffce85','landed':'#c6b1e4','hangar':'#c6b1e4','ground':'#d9c08f'}
LEFT=Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter
RIGHT=Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter
CENTER=Qt.AlignmentFlag.AlignCenter
NO_PEN=Qt.PenStyle.NoPen;NO_BRUSH=Qt.BrushStyle.NoBrush
SMALLEST=10   # Pixels. Text that still does not fit at this size is cut with "…".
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
# Right-hand detail lines (mirrored to the left), canopy (y, half width, half height) and engines (x, y, half width).
DETAIL={
    'spaceship':(((.2,-.05),(.72,.45)),((.12,-.45),(.14,.7)),((.3,.5),(.24,.05))),
    'fighter':(((.17,.02),(.82,.52)),((.1,-.4),(.12,.6)),((.28,.42),(.2,.05))),
    'hauler':(((.42,-.3),(.12,-.3)),((.42,0),(.12,0)),((.42,.3),(.12,.3)),((.12,-.62),(.12,.7))),
    'industrial':(((.4,-.1),(.14,-.2)),((.3,-.42),(.7,-.54)),((.44,.25),(.14,.25)),((.14,-.5),(.14,.75))),
    'ground':(((.32,-.6),(.32,.7)),((.5,-.3),(.32,-.3)),((.5,.35),(.32,.35))),
    'gravlev':(((.09,-.4),(.1,.75)),((.18,.1),(.1,.2))),
    'boat':(((.26,-.4),(.28,.8)),((.28,.3),(0,.3))),
}
CANOPY={'spaceship':(-.48,.07,.2),'fighter':(-.42,.065,.22),'hauler':(-.8,.13,.07),'industrial':(-.6,.09,.13),'ground':(-.55,.24,.14),'gravlev':(-.25,.06,.2),'boat':(-.1,.2,.16)}
ENGINES={'spaceship':((.12,.82,.07),),'fighter':((.23,.75,.06),),'hauler':((.5,.85,.09),(.16,.85,.08)),'industrial':((.2,.85,.07),),'ground':(),'gravlev':((.1,.9,.08),),'boat':((.24,.9,.09),)}


def color(name,alpha=255):
    c=QColor(SEV_COLOR.get(name,ACCENT.get(name,name)));c.setAlpha(max(0,min(255,int(alpha))));return c


def blend(a,b,k):
    a=QColor(a);b=QColor(b);k=clamp(k)
    return QColor(*(round(mix(x,y,k)) for x,y in zip(a.getRgb(),b.getRgb())))


@lru_cache(maxsize=256)
def font(family,size,bold):
    f=QFont(family);f.setPixelSize(size);f.setBold(bold);return f,QFontMetricsF(f)


def text(p,rect,value,size,col=None,align=CENTER,bold=False):
    """Draw text no larger than `size`, shrunk and then shortened until a single line fits its box."""
    family=p.font().family();size=max(SMALLEST,int(size));f,m=font(family,size,bold)
    if '\n' not in value:
        width=m.horizontalAdvance(value)
        if width>rect.width()>0:
            size=max(SMALLEST,min(size,int(size*rect.width()/width)));f,m=font(family,size,bold)
            if m.horizontalAdvance(value)>rect.width():value=m.elidedText(value,Qt.TextElideMode.ElideRight,rect.width())
    p.setFont(f);p.setPen(QColor(col or COLORS['text']));p.drawText(rect,int(align),value)


def bar(p,rect,fraction,col,label=None,track='#17171d'):
    """Rounded gauge. The label sits on the track and turns dark where the fill covers it, so it stays readable."""
    r=rect.height()/2;p.setPen(NO_PEN);p.setBrush(QColor(track));p.drawRoundedRect(rect,r,r)
    fill=QPainterPath()
    if fraction is not None and fraction>0:
        shape=QPainterPath();shape.addRoundedRect(rect,r,r);part=QPainterPath();part.addRect(QRectF(rect.x(),rect.y(),rect.width()*clamp(fraction),rect.height()))
        fill=shape.intersected(part);g=QLinearGradient(rect.topLeft(),rect.bottomLeft());g.setColorAt(0,QColor(col).lighter(112));g.setColorAt(1,QColor(col).darker(122))
        p.setBrush(g);p.drawPath(fill)
    if label:
        size=rect.height()*0.68;text(p,rect,label,size,COLORS['text'],bold=True)
        if not fill.isEmpty():p.save();p.setClipPath(fill);p.setBrush(QColor(col).darker(110));p.setPen(NO_PEN);p.drawPath(fill);text(p,rect,label,size,'#17171d',bold=True);p.restore()


def arc(p,cx,cy,r,start,span,col,width,glow=True):
    """Arc in degrees (0 is right, counter-clockwise), with a soft halo behind it."""
    box=QRectF(cx-r,cy-r,r*2,r*2);p.setBrush(NO_BRUSH)
    if glow:
        halo=QColor(col);halo.setAlpha(col.alpha()//6);pen=QPen(halo,width*1.9);pen.setCapStyle(Qt.PenCapStyle.FlatCap);p.setPen(pen);p.drawArc(box,round(start*16),round(span*16))
    pen=QPen(col,width);pen.setCapStyle(Qt.PenCapStyle.FlatCap);p.setPen(pen);p.drawArc(box,round(start*16),round(span*16))


def halo(p,cx,cy,rx,ry,col,alpha):
    """Soft round glow, brightest in the middle."""
    if alpha<=0 or rx<=0 or ry<=0:return
    p.save();p.translate(cx,cy);p.scale(1,ry/rx);g=QRadialGradient(QPointF(0,0),rx);c=QColor(col)
    for at,part in ((0,1.0),(0.4,0.45),(1,0.0)):c.setAlpha(int(min(255,alpha)*part));g.setColorAt(at,c)
    p.setPen(NO_PEN);p.setBrush(g);p.drawEllipse(QPointF(0,0),rx,rx);p.restore()


def card(p,rect,col=None,alpha=0,radius=8):
    """Panel behind a group of readings: a dark sheet with a thin rim, tinted when `col` is given."""
    p.setBrush(QColor(28,28,36,205));p.setPen(QPen(QColor(255,255,255,18),1));p.drawRoundedRect(rect,radius,radius)
    if col is not None:p.setBrush(color(col,alpha));p.setPen(QPen(color(col,min(255,alpha*4)),1.2));p.drawRoundedRect(rect,radius,radius)


def ship_path(kind,cx,cy,size,sx=1.0,sy=1.0):
    pts=SHAPES.get(kind,SHAPES['spaceship'])
    return QPolygonF([QPointF(cx+x*size*sx,cy+y*size*sy) for x,y in pts])


def draw_ship(p,kind,cx,cy,size,sx,sy,rim,*,lean=0.0,thrust=0.0,boost=0.0,t=0.0,damage=0.0,bright=0.0):
    """The ship seen from above: engine flames, shaded hull, panel lines, canopy. `lean` (-1..1) moves the light with the bank."""
    kind=kind if kind in SHAPES else 'spaceship';at=lambda x,y:QPointF(cx+x*size*sx,cy+y*size*sy)
    for i,(ex,ey,ew) in enumerate(ENGINES[kind]):
        for side in (-1,1):
            flick=0.5+0.5*math.sin(t*31+i*2+side)*math.sin(t*17+i);long=size*(0.1+0.55*thrust+0.45*boost)*(0.88+0.12*flick)
            top=at(side*ex,ey);w=ew*size*sx*1.25
            for width,reach,col,alpha in ((1.0,1.0,blend(rim,'#ffb35c',boost),150),(0.5,0.62,QColor('#ffffff'),210)):
                g=QLinearGradient(top,QPointF(top.x(),top.y()+long*reach));c=QColor(col);c.setAlpha(int(alpha*min(1,0.35+thrust+boost)));g.setColorAt(0,c);c=QColor(col);c.setAlpha(0);g.setColorAt(1,c)
                flame=QPainterPath(QPointF(top.x()-w*width,top.y()));flame.quadTo(QPointF(top.x()-w*width*0.8,top.y()+long*reach*0.5),QPointF(top.x(),top.y()+long*reach))
                flame.quadTo(QPointF(top.x()+w*width*0.8,top.y()+long*reach*0.5),QPointF(top.x()+w*width,top.y()));p.setPen(NO_PEN);p.setBrush(g);p.drawPath(flame)
    hull=ship_path(kind,cx,cy,size,sx,sy);body=QLinearGradient(cx-size*sx,cy-size*0.2,cx+size*sx,cy+size*0.2)
    dark,light=blend('#30303c','#8d86c0',bright),blend('#9a9ab2','#ffffff',bright);mid=clamp(0.5+0.32*lean)
    body.setColorAt(0,blend(dark,light,clamp(-lean)));body.setColorAt(max(0.02,min(0.98,mid)),blend('#74748c',light,0.35+0.3*abs(lean)));body.setColorAt(1,blend(dark,light,clamp(lean)))
    edge=QPen(QColor(rim),max(1.4,size*0.022));edge.setJoinStyle(Qt.PenJoinStyle.RoundJoin);p.setBrush(body);p.setPen(edge);p.drawPolygon(hull)
    if damage>0:p.setBrush(color('critical',150*damage));p.setPen(NO_PEN);p.drawPolygon(hull)
    p.setPen(QPen(QColor(16,16,24,120),max(1,size*0.012)))
    for a,b in DETAIL[kind]:
        for side in (-1,1):p.drawLine(at(side*a[0],a[1]),at(side*b[0],b[1]))
    y,cw,ch=CANOPY[kind];glass=QLinearGradient(at(0,y-ch),at(0,y+ch));glass.setColorAt(0,QColor(rim).lighter(135));glass.setColorAt(1,QColor('#23283a'))
    p.setBrush(glass);p.setPen(QPen(QColor(12,12,18,170),1));p.drawEllipse(at(0,y),cw*size*sx,ch*size*sy)


class Stars:
    """Fixed points in the world that the ship flies over. `move` slides them against the ship's real speed and heading."""
    SPAN=2.0;POINTS=tuple(((i*0.754877666)%1*2,(i*0.569840291)%1*2,0.35+0.65*((i*0.381966)%1)) for i in range(1,75))
    def __init__(self):self.x=self.y=0.0
    def move(self,heading,pace,dt):
        a=math.radians(heading or 0);self.x+=math.sin(a)*pace*dt;self.y-=math.cos(a)*pace*dt   # Not wrapped here: each depth wraps on its own in `draw`.

    def draw(self,p,w,h,cx,cy,heading,pace,col,alpha=1.0):
        size=max(w,h)*0.62;a=-math.radians(heading or 0);ca,sa=math.cos(a),math.sin(a);tail=min(46.0,pace*size*0.05)
        for x,y,depth in self.POINTS:
            dx=(x-self.x*depth+1)%self.SPAN-1;dy=(y-self.y*depth+1)%self.SPAN-1   # Farther points move less.
            sx=cx+(dx*ca-dy*sa)*size;sy=cy+(dx*sa+dy*ca)*size
            if not (-40<sx<w+40 and -60<sy<h+40):continue
            near=clamp((1-max(abs(dx),abs(dy)))*5);c=QColor(col);c.setAlpha(int(150*depth*near*alpha));p.setPen(QPen(c,0.8+1.3*depth))
            p.drawLine(QPointF(sx,sy-tail*depth),QPointF(sx,sy+0.5))


class Display(QWidget):
    """Base for one live display: the latest view, the animation clock and its glides. Subclasses override `draw`."""
    def __init__(self,parent=None):
        super().__init__(parent);self.view=None;self.t=0.0;self.now=0.0;self.dt=0.0;self.still=False;self.shape=None;self.glide=Glides();self.cost=0.0;self.backdrop=None;self.tint=QColor(ACCENT['offline'])
        self.setMinimumSize(320,200);self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)   # Every pixel is painted, so Qt need not clear first.

    def set_view(self,view,t):
        self.view=view;self.dt=max(0.0,min(1.0,t-self.now)) if self.now else 0.0;self.now=t
        self.t=0.0 if self.still else t   # `t` drives decoration only; reduced motion stops it.
        self.tint=self.accent() if self.still or not self.dt else blend(self.tint,self.accent(),1-math.exp(-self.dt*7))
        self.update()

    def follow(self,key,target,**kw):return self.glide(key,target,self.dt,self.still,**kw)
    def kind(self,values):
        kind=values.get('vehicle_type','spaceship');return self.shape if kind=='spaceship' and self.shape else kind
    def accent(self):return QColor(ACCENT.get(self.view.scene if self.view else 'offline',COLORS['muted']))
    def unit(self):return max(11.0,min(24.0,self.width()/58,self.height()/20))   # Base text size for this window.

    def paintEvent(self,_):
        start=time.perf_counter();p=self.begin()
        try:self.draw(p)
        finally:p.end()
        self.cost=(time.perf_counter()-start)*1000

    def draw(self,p):raise NotImplementedError

    def begin(self):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.drawPixmap(0,0,self.background());return p

    def ambient(self):
        """Strength of the wide accent glow behind the scene, 0 for none."""
        return 0

    def background(self):
        """Gradient, accent glow and fine grid. Kept as a picture while size and colour stay the same: the wide glow is the costliest part."""
        ratio=self.devicePixelRatioF();glow=round(self.ambient());key=(self.width(),self.height(),ratio,glow,self.tint.rgb() if glow else 0)
        if self.backdrop is None or self.backdrop[0]!=key:
            w,h=self.width(),self.height();picture=QPixmap(max(1,round(w*ratio)),max(1,round(h*ratio)));picture.setDevicePixelRatio(ratio);picture.fill(QColor('#17171e'))
            p=QPainter(picture);g=QLinearGradient(0,0,0,h);g.setColorAt(0,QColor('#1c1c27'));g.setColorAt(1,QColor('#16161c'));p.fillRect(0,0,w,h,g);halo(p,w/2,h*0.48,w*0.5,h*0.75,self.tint,glow)
            p.setPen(QPen(QColor(198,177,228,9),1));step=44
            for x in range(int(w/2)%step,w,step):p.drawLine(x,0,x,h)
            for y in range(int(h/2)%step,h,step):p.drawLine(0,y,w,y)
            p.end();self.backdrop=(key,picture)
        return self.backdrop[1]

    def waiting(self,p,message):
        """Nothing to show yet: a slow radar sweep over the message."""
        w,h=self.width(),self.height();u=self.unit();title,_,hint=message.partition('\n');r=min(w*0.3,h*0.26);cx,cy=w/2,h*0.38;c=QColor(COLORS['accent'])
        for i in range(3):arc(p,cx,cy,r*(i+1)/3,0,360,color(COLORS['accent'],34+10*i),1.2,False)
        p.setPen(QPen(color(COLORS['accent'],28),1));p.drawLine(QPointF(cx-r,cy),QPointF(cx+r,cy));p.drawLine(QPointF(cx,cy-r),QPointF(cx,cy+r))
        lead=(self.t*70)%360
        if not self.still:
            for i in range(24):c.setAlpha(int(70*(1-i/24)**1.6));p.setPen(NO_PEN);p.setBrush(c);p.drawPie(QRectF(cx-r,cy-r,r*2,r*2),round((90-lead+i*2.5)*16),44)
        halo(p,cx,cy,r*0.3,r*0.3,c,150);p.setBrush(QColor(COLORS['accent']));p.setPen(NO_PEN);p.drawEllipse(QPointF(cx,cy),r*0.05+1,r*0.05+1)
        text(p,QRectF(12,h*0.7,w-24,u*1.7),title,u*1.25,COLORS['text'],bold=True)
        if hint:text(p,QRectF(12,h*0.7+u*1.8,w-24,u*1.5),hint,u,COLORS['muted'])
