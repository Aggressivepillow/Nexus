import importlib.util,os,unittest

@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class WheelGuardTests(unittest.TestCase):
    def test_form_values_unchanged_page_scrolls_and_keyboard_works(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtCore import QPoint,QPointF,Qt
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtWidgets import QApplication,QWidget,QScrollArea,QVBoxLayout,QComboBox,QSpinBox,QSlider
        from sc_copilot.wheel_guard import FormWheelGuard
        app=QApplication.instance() or QApplication([])
        root=QWidget();layout=QVBoxLayout(root);page=QScrollArea();layout.addWidget(page)
        form=QWidget();fields=QVBoxLayout(form)
        combo=QComboBox();combo.addItems(['A','B','C']);combo.setCurrentIndex(1)
        spin=QSpinBox();spin.setRange(0,100);spin.setValue(50)
        slider=QSlider(Qt.Orientation.Horizontal);slider.setRange(0,100);slider.setValue(50)
        for field in (combo,spin,slider):fields.addWidget(field)
        form.setMinimumHeight(1200);page.setWidget(form);page.setWidgetResizable(True)
        root.resize(400,300);guard=FormWheelGuard(root);root.show();app.processEvents()
        try:
            for field in (combo,spin,spin.lineEdit(),slider):
                page.verticalScrollBar().setValue(0)
                field.setFocus()
                pos=QPoint(3,3)
                event=QWheelEvent(QPointF(pos),QPointF(field.mapToGlobal(pos)),QPoint(),QPoint(0,-120),
                    Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.NoScrollPhase,False)
                QApplication.sendEvent(field,event)
                self.assertGreater(page.verticalScrollBar().value(),0)
                self.assertEqual(combo.currentIndex(),1)
                self.assertEqual(spin.value(),50)
                self.assertEqual(slider.value(),50)
            combo.setCurrentIndex(2);spin.stepUp();slider.setValue(75)
            self.assertEqual((combo.currentIndex(),spin.value(),slider.value()),(2,51,75))
        finally:
            app.removeEventFilter(guard);root.close();root.deleteLater();app.processEvents()
