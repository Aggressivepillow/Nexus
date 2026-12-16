"""Keep mouse-wheel navigation from silently editing form values."""
from PySide6.QtCore import QObject,QEvent,QPointF
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication,QWidget,QComboBox,QAbstractSpinBox,QSlider,QDial,QAbstractItemView,QScrollArea,QTabBar,QTabWidget

def scroll_page(control,event):
    """Consume wheel input on a form control; forward only to a page viewport."""
    widget=control.parentWidget()
    while widget is not None:
        if isinstance(widget,QScrollArea):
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
    def wheelEvent(self,event):
        scroll_page(self,event)


from PySide6.QtWidgets import QSpinBox

class PageIntegerSpinBox(QSpinBox):
    def wheelEvent(self,event):
        scroll_page(self,event)


class ClickTabBar(QTabBar):
    def wheelEvent(self,event):
        # Tab selection must be deliberate, not an accidental wheel gesture.
        event.accept()


class ClickTabWidget(QTabWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setTabBar(ClickTabBar(self))


class FormWheelGuard(QObject):
    def __init__(self,owner):
        super().__init__(owner)
        self.owner=owner
        QApplication.instance().installEventFilter(self)

    def eventFilter(self,target,event):
        if event.type()!=QEvent.Type.Wheel or not isinstance(target,QWidget):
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
        if control is None:return False
        widget=control.parentWidget()
        while widget is not None and widget is not self.owner:
            widget=widget.parentWidget()
        if widget is not self.owner:return False
        if isinstance(control,QTabBar):
            event.accept()
        else:
            scroll_page(control,event)
        return True
