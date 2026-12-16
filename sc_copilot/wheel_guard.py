"""Keep mouse-wheel navigation from silently editing form values."""
from PySide6.QtCore import QObject,QEvent,QPointF
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication,QWidget,QComboBox,QAbstractSpinBox,QSlider,QDial,QAbstractItemView,QScrollArea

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
            if isinstance(widget,(QComboBox,QAbstractSpinBox,QSlider,QDial)):
                control=widget
                break
            widget=widget.parentWidget()
        if control is None:return False
        page=None
        widget=control.parentWidget()
        while widget is not None and widget is not self.owner:
            if page is None and isinstance(widget,QScrollArea):page=widget
            widget=widget.parentWidget()
        if widget is not self.owner:return False
        # Even a previously focused field must not change under the mouse wheel.
        if page is not None:
            viewport=page.viewport()
            position=QPointF(viewport.mapFromGlobal(event.globalPosition().toPoint()))
            forwarded=QWheelEvent(position,event.globalPosition(),event.pixelDelta(),
                                  event.angleDelta(),event.buttons(),event.modifiers(),
                                  event.phase(),event.inverted())
            QApplication.sendEvent(viewport,forwarded)
        event.accept()
        return True
