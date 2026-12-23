"""Keep mouse-wheel navigation from silently editing form values, and make pages, tabs and buttons move smoothly."""
from PySide6.QtCore import QObject,QEvent,QPointF,QRect,QRectF,Qt
from PySide6.QtGui import QColor,QPainter,QWheelEvent
from PySide6.QtWidgets import QApplication,QStyle,QStyleOptionComboBox,QStylePainter,QWidget,QComboBox,QAbstractScrollArea,QAbstractSpinBox,QSlider,QDial,QAbstractItemView,QPushButton,QScrollArea,QTabBar,QTabWidget
from .motion_qt import Fade,animation,hover,scroll,still
from .theme import COLORS

def glide_page(area,event):
    """Glide a page for a real mouse-wheel notch. False leaves touchpads (already smooth), reduced motion and tests alone."""
    bar=area.verticalScrollBar();angle=event.angleDelta().y()
    if still() or not event.spontaneous() or not angle or not event.pixelDelta().isNull() or event.modifiers() or bar.maximum()<=bar.minimum():return False
    scroll(bar,angle);event.accept();return True


def scroll_page(control,event):
    """Consume wheel input on a form control; forward only to a page viewport."""
    widget=control.parentWidget()
    while widget is not None:
        if isinstance(widget,QScrollArea):
            if glide_page(widget,event):break
            viewport=widget.viewport()
            position=QPointF(viewport.mapFromGlobal(event.globalPosition().toPoint()))
            forwarded=QWheelEvent(position,event.globalPosition(),event.pixelDelta(),
                                  event.angleDelta(),event.buttons(),event.modifiers(),
                                  event.phase(),event.inverted())
            QApplication.sendEvent(viewport,forwarded)
            break
        widget=widget.parentWidget()
    event.accept()


class PageComboBox(QComboBox):
    def paintEvent(self,_):
        """A choice too long for the box ends in dots, not in the middle of a letter."""
        p=QStylePainter(self);option=QStyleOptionComboBox();self.initStyleOption(option);style=self.style()
        room=style.subControlRect(QStyle.ComplexControl.CC_ComboBox,option,QStyle.SubControl.SC_ComboBoxEditField,self).width()
        if option.fontMetrics.horizontalAdvance(option.currentText)>room+3:option.currentText=option.fontMetrics.elidedText(option.currentText,Qt.TextElideMode.ElideRight,max(0,room))
        p.drawComplexControl(QStyle.ComplexControl.CC_ComboBox,option);p.drawControl(QStyle.ControlElement.CE_ComboBoxLabel,option);p.end()
    def showPopup(self):
        """The open list is as wide as its longest choice."""
        view=self.view();view.setMinimumWidth(min(view.sizeHintForColumn(self.modelColumn())+34,self.screen().availableGeometry().width()));super().showPopup()
    def wheelEvent(self,event):
        scroll_page(self,event)


from PySide6.QtWidgets import QSpinBox

class PageIntegerSpinBox(QSpinBox):
    def wheelEvent(self,event):
        scroll_page(self,event)


class ClickTabBar(QTabBar):
    """Tabs with a lilac underline that glides to the picked tab."""
    def __init__(self,parent=None):
        super().__init__(parent);self.setDrawBase(False);self.line=None;self.goal=None;self.anim=animation(self,240,self.move_line);self.currentChanged.connect(self.follow)
    def move_line(self,rect):self.line=QRectF(rect);self.update()
    def target(self):
        rect=self.tabRect(self.currentIndex());return QRectF(rect.x()+8,rect.bottom()-2,max(0,rect.width()-16),3) if rect.isValid() else None
    def follow(self,*_):
        self.goal=self.target();self.anim.stop()
        if self.goal is None or self.line is None or still() or not self.isVisible():self.line=self.goal;self.update();return
        self.anim.setStartValue(self.line);self.anim.setEndValue(self.goal);self.anim.start()
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.goal!=self.target():self.anim.stop();self.goal=self.line=self.target()   # Tabs were resized or scrolled.
        if self.line is None:return
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(COLORS['accent']))
        p.drawRoundedRect(self.line,1.5,1.5);p.end()
    def wheelEvent(self,event):
        # Tab selection must be deliberate, not an accidental wheel gesture.
        event.accept()


class ClickTabWidget(QTabWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setTabBar(ClickTabBar(self));self.setDocumentMode(True);self.tabBar().setDrawBase(False)
        self.page_fade=Fade(self);self.shown=None;self.tabBar().installEventFilter(self);self.currentChanged.connect(self.picked)

    def eventFilter(self,target,event):
        """Fade between pages when you pick a tab yourself (mouse or arrow keys)."""
        if target is self.tabBar() and event.type() in (QEvent.Type.MouseButtonPress,QEvent.Type.KeyPress):self.shown=self.currentWidget()
        elif target is self.tabBar() and event.type() in (QEvent.Type.MouseButtonRelease,QEvent.Type.KeyRelease):self.shown=None
        return super().eventFilter(target,event)

    def picked(self,_):
        old,self.shown=self.shown,None
        if old is not None and old is not self.currentWidget():self.fade_from(old)

    def fade_from(self,old):
        new=self.currentWidget()
        if still() or new is None or not self.isVisible():return
        area=QRect(new.mapTo(self,new.rect().topLeft()),new.size());self.page_fade.start(old.grab(),area,COLORS['accent'])


LIGHT=(QEvent.Type.Enter,QEvent.Type.Leave,QEvent.Type.EnabledChange)

class FormWheelGuard(QObject):
    def __init__(self,owner):
        super().__init__(owner)
        self.owner=owner
        QApplication.instance().installEventFilter(self)

    def eventFilter(self,target,event):
        kind=event.type()
        if kind in LIGHT and isinstance(target,QPushButton):hover(target,kind==QEvent.Type.Enter)
        if kind!=QEvent.Type.Wheel or not isinstance(target,QWidget):
            return False
        control=None
        widget=target
        while widget is not None:
            # A deliberately opened dropdown or ordinary list keeps native scrolling.
            if isinstance(widget,QAbstractItemView):return False
            if isinstance(widget,(QComboBox,QAbstractSpinBox,QSlider,QDial,QTabBar)):
                control=widget
                break
            widget=widget.parentWidget()
        if control is None:
            page=target
            while page is not None:   # The innermost scrolling widget under the mouse: glide it when it is a page.
                if isinstance(page,QAbstractScrollArea) and page.verticalScrollBar().maximum()>page.verticalScrollBar().minimum():
                    return isinstance(page,QScrollArea) and glide_page(page,event)
                page=page.parentWidget()
            return False
        widget=control.parentWidget()
        while widget is not None and widget is not self.owner:
            widget=widget.parentWidget()
        if widget is not self.owner:return False
        if isinstance(control,QTabBar):
            event.accept()
        else:
            scroll_page(control,event)
        return True
