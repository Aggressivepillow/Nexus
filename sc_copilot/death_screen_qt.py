"""The death screen itself and its card in Settings > Voice.

An ordinary window of Nexus, on top of the others, that clicks and keys pass through and that never takes the focus. Nothing is put
inside the game, nothing of the game or the screen is read, and nothing is pressed. A window like this can't be seen over a game in
exclusive Fullscreen. The sound goes through event_sounds_qt's player, so the microphone is closed while it plays.
"""
import math
import time

from PySide6.QtCore import QPointF,QRectF,Qt,QTimer
from PySide6.QtGui import QColor,QFont,QFontMetricsF,QGuiApplication,QLinearGradient,QPainter,QPainterPath,QPen
from PySide6.QtWidgets import QFileDialog,QLineEdit,QPushButton,QWidget

from .death_screen import Director,KEYS,LOOKS,Pool,SHOWN,TYPES,UNDER,made
from .motion_qt import still
from .sections_qt import heading
from .settings_qt import Switch
from .wheel_guard import PageComboBox

IN={'street':0.25,'ember':1.6}
OUT=0.8
NOTE=('A window on top of the game that you can click and type through. It goes away by itself. It does not show over a game in Fullscreen: set the '
      'game to Borderless in its graphics options. CIG has not approved it. You died comes from game telemetry, a lost ship from the live game log. '
      'The sound uses the Loudness above.')


class Overlay(QWidget):
    def __init__(self):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint
                         |Qt.WindowType.WindowTransparentForInput|Qt.WindowType.WindowDoesNotAcceptFocus)
        for flag in (Qt.WidgetAttribute.WA_TranslucentBackground,Qt.WidgetAttribute.WA_ShowWithoutActivating,
                     Qt.WidgetAttribute.WA_TransparentForMouseEvents):self.setAttribute(flag)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose,False);self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWindowTitle('Nexus death screen')
        self.look='street';self.word='';self.under='';self.started=0.0;self.clock=time.monotonic
        self.timer=QTimer(self);self.timer.setInterval(33);self.timer.timeout.connect(self.step)

    def begin(self,look,word,under,area):
        self.look,self.word,self.under=look,word,under;self.started=self.clock()
        self.setGeometry(area);self.setWindowOpacity(1.0 if still() else 0.0);self.show();self.raise_();self.timer.start();self.update()

    def age(self):return self.clock()-self.started

    def step(self):
        age=self.age()
        if age>=SHOWN:self.end();return
        fade=1.0 if still() else max(0.0,min(1.0,age/IN[self.look],(SHOWN-age)/OUT))
        self.setWindowOpacity(fade)
        if not still() and age<(0.5 if self.look=='street' else SHOWN-OUT):self.update()   # later only the whole window fades

    def end(self):self.timer.stop();self.hide()

    # Drawing --------------------------------------------------------------------------------------------------------
    def lettering(self,p,text,font,centre,fill,edge=None,width=0.9):
        """Text centred on a point, made smaller when it would be wider than its share of the screen."""
        wide=QFontMetricsF(font).horizontalAdvance(text);room=self.width()*width
        if wide>room:font.setPixelSize(max(12,int(font.pixelSize()*room/wide)));wide=QFontMetricsF(font).horizontalAdvance(text)
        m=QFontMetricsF(font);path=QPainterPath();path.addText(QPointF(centre.x()-wide/2,centre.y()+(m.ascent()-m.descent())/2),font,text)
        if edge is not None:p.strokePath(path,QPen(edge,max(2.0,font.pixelSize()*0.07),Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
        p.fillPath(path,fill)

    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w,h=self.width(),self.height();age=self.age();moving=not still()
        if self.look=='street':self.street(p,w,h,min(1.0,age/0.4) if moving else 1.0)
        else:self.ember(p,w,h,min(1.0,age/(SHOWN-OUT)) if moving else 0.6)

    def street(self,p,w,h,k):
        p.fillRect(self.rect(),QColor(46,46,52,150))
        band=h*0.26;p.fillRect(QRectF(0,h/2-band/2,w,band),QColor(8,8,10,170))
        font=QFont();font.setFamilies(['Bahnschrift Condensed','Impact','Arial Narrow','DejaVu Sans'])
        font.setPixelSize(max(12,int(h*0.15*(1+0.5*(1-k)**3))));font.setBold(True);font.setItalic(True)
        self.lettering(p,self.word,font,QPointF(w/2,h/2-h*0.02),QColor('#f2a33c'),QColor(10,8,6))
        small=QFont(font);small.setItalic(False);small.setPixelSize(max(10,int(h*0.028)))
        self.lettering(p,self.under.upper(),small,QPointF(w/2,h/2+h*0.09),QColor('#f1eee9'))

    def ember(self,p,w,h,k):
        band=QLinearGradient(0,h*0.32,0,h*0.68)
        for stop,alpha in ((0,0),(0.28,215),(0.72,215),(1,0)):band.setColorAt(stop,QColor(0,0,0,alpha))
        p.fillRect(self.rect(),QColor(0,0,0,70));p.fillRect(QRectF(0,h*0.32,w,h*0.36),band)
        font=QFont();font.setFamilies(['Palatino Linotype','Book Antiqua','Georgia','DejaVu Serif'])
        font.setPixelSize(max(12,int(h*0.095*(0.94+0.1*k))));font.setLetterSpacing(QFont.SpacingType.PercentageSpacing,112+14*k)
        glow=QColor(150,20,24,int(70+40*math.sin(k*math.pi)))
        self.lettering(p,self.word,font,QPointF(w/2,h/2-h*0.015),QColor('#c3252c'),glow)
        small=QFont(font);small.setPixelSize(max(10,int(h*0.022)));small.setLetterSpacing(QFont.SpacingType.PercentageSpacing,130)
        self.lettering(p,self.under,small,QPointF(w/2,h/2+h*0.085),QColor('#b9aca0'))


class DeathScreen:
    def __init__(self,owner,sounds,form,data_dir,settings):
        self.owner=owner;self.sounds=sounds;self.director=Director();self.pool=Pool(data_dir/'death_sounds');self.made=data_dir/'death_sounds_made'
        self.overlay=None
        form.addRow(heading('Death screen'))
        self.enabled=Switch('Show a death screen with a sound when I die or lose my ship');self.enabled.setChecked(settings['death_screen']);form.addRow(self.enabled)
        self.look=PageComboBox()
        for key,title in LOOKS.items():self.look.addItem(title,key)
        self.look.setCurrentIndex(max(0,self.look.findData(settings['death_screen_look'])));form.addRow('Look',self.look)
        self.screens=PageComboBox();self.screens.addItem('Main screen','')
        for screen in QGuiApplication.screens():self.screens.addItem(screen.name(),screen.name())
        self.screens.setCurrentIndex(max(0,self.screens.findData(settings['death_screen_monitor'])));form.addRow('Show it on',self.screens)
        self.words={'death':QLineEdit(settings['death_screen_words']),'ship-lost':QLineEdit(settings['death_screen_ship_words'])}
        for key,title in (('death','My words when I die'),('ship-lost','My words for a lost ship')):
            field=self.words[key];field.setMaxLength(200);field.setPlaceholderText('Leave empty for the built-in ones; separate several with commas');form.addRow(title,field)
        self.builtin=Switch('Keep the built-in sounds in the shuffle');self.builtin.setChecked(settings['death_screen_builtin']);form.addRow(self.builtin)
        self.add,self.clear,self.preview,self.preview_ship=(QPushButton(t) for t in ('Add my own sounds','Remove my added sounds','Preview: you died','Preview: ship lost'))
        for button in (self.add,self.clear,self.preview,self.preview_ship):form.addRow(button)
        from .desktop import WrappedNote
        self.status=WrappedNote('');form.addRow(self.status);form.addRow(WrappedNote(NOTE))
        self.enabled.toggled.connect(self.choose)
        self.builtin.toggled.connect(lambda on:(owner.remember_choice('death_screen_builtin',on),self.show_count()))
        self.look.currentIndexChanged.connect(lambda _:owner.remember_choice('death_screen_look',self.look.currentData()))
        self.screens.currentIndexChanged.connect(lambda _:owner.remember_choice('death_screen_monitor',self.screens.currentData()))
        for key,setting in (('death','death_screen_words'),('ship-lost','death_screen_ship_words')):
            self.words[key].editingFinished.connect(lambda key=key,setting=setting:owner.remember_choice(setting,self.words[key].text()))
        self.add.clicked.connect(self.browse);self.clear.clicked.connect(self.remove)
        self.preview.clicked.connect(lambda:self.example('death'));self.preview_ship.clicked.connect(lambda:self.example('ship-lost'))
        self.show_count()

    # The card -----------------------------------------------------------------------------------------------------
    def choose(self,on):
        self.owner.remember_choice('death_screen',on)
        if not on:self.stop();self.sounds.stop()

    def show_count(self):
        count=len(self.pool.files());self.clear.setEnabled(bool(count))
        text=f'{count} of your own sound{"s" if count!=1 else ""} in the shuffle.' if count else 'Only the built-in sounds so far.'
        if not count and not self.builtin.isChecked():text+=' Add one of yours, or the built-in ones keep playing.'
        self.status.setText(text+' A file chosen above for "You died" or "You lost your ship" joins too.')

    def browse(self):
        paths,_=QFileDialog.getOpenFileNames(self.owner,'Add sounds to the death screen','','Sounds ('+' '.join('*'+t for t in TYPES)+')')
        if paths:self.use(paths)

    def use(self,paths):
        self.sounds.stop();problem=''     # Windows keeps a playing file locked
        for path in paths:
            try:self.pool.add(path)
            except ValueError as exc:problem=str(exc)
            except OSError as exc:problem='Could not copy that file ('+type(exc).__name__+').'
        self.show_count()
        if problem:self.status.setText(problem)

    def remove(self):
        self.sounds.stop()
        try:self.pool.clear()
        except OSError as exc:self.status.setText('Could not remove them ('+type(exc).__name__+'). Try again in a moment.');return
        self.show_count()

    def example(self,key):
        if self.owner.capturing():return
        self.sounds.stop();self.show(key,'',True,preview=True)

    # What happened ------------------------------------------------------------------------------------------------
    def happened(self,found,now,name=''):
        """Called with the events just seen. Returns the ones it has taken over, so their ordinary sound stays silent."""
        if not self.enabled.isChecked():return ()
        taken=tuple(k for k in found if k in KEYS)
        if not taken:return ()
        key='death' if 'death' in taken else taken[0]
        fresh=self.director.moment(key,now)
        if fresh is not None:self.show(key,name,fresh)
        return taken

    def area(self):
        wanted=self.screens.currentData()
        screen=next((s for s in QGuiApplication.screens() if s.name()==wanted),QGuiApplication.primaryScreen())
        return screen.geometry()

    def show(self,key,name,sound,preview=False):
        own=self.pool.files();chosen=self.sounds.library.file(key)
        if chosen is not None:own.append(chosen)
        look,word,pick=self.director.pick(key,self.look.currentData(),self.builtin.isChecked(),own,self.words[key].text())
        if self.overlay is None:self.overlay=Overlay()
        under=UNDER[key]+(f': {name}' if name and key=='ship-lost' else '')
        self.overlay.begin(look,word,under,self.area())
        if not sound or not self.sounds.level.value():return
        try:path=made(pick,self.made) if isinstance(pick,str) else pick
        except OSError:self.status.setText('Could not write the sound file.');return
        self.sounds.stop()
        if preview:self.sounds.play(key,path)
        else:self.sounds.want(key,time.monotonic(),path)

    def stop(self):
        if self.overlay is not None:self.overlay.end()
