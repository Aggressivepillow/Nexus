import importlib.util
import os
import unittest
from sc_copilot.hud_contrast import contrast_table


class ContrastTests(unittest.TestCase):
    def test_stretch(self):
        sample=bytes([0]+[90,100,110]*100+[255])
        normal=contrast_table(sample)
        self.assertEqual((normal[90],normal[100],normal[110]),(0,128,255))
        self.assertEqual(contrast_table(sample,True)[90],255)
        self.assertEqual(contrast_table(b'aaa'),bytes(range(256)))
        with self.assertRaises(ValueError):contrast_table(b'')

    @unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt required')
    def test_crop_and_reset(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QImage,QColor
        from PySide6.QtCore import QRect,Qt,QPoint
        from PySide6.QtTest import QTest
        from sc_copilot.assisted_review import prepare,RegionLabel
        app=QApplication.instance() or QApplication([])
        image=QImage(100,80,QImage.Format.Format_RGB32)
        image.fill(QColor(90,90,90))
        image.setPixelColor(10,10,QColor(120,120,120))
        label=RegionLabel(image)
        label.show()
        try:
            QTest.mousePress(label,Qt.MouseButton.LeftButton,pos=QPoint(10,10))
            QTest.mouseRelease(label,Qt.MouseButton.LeftButton,pos=QPoint(40,30))
            self.assertEqual(label.region,QRect(10,10,31,21))
            crop=prepare(image,label.region,0)
            self.assertEqual(crop.pixelColor(0,0).red(),120)
            boosted=prepare(image,label.region,1)
            self.assertEqual(boosted.width(),62)
            self.assertEqual(boosted.pixelColor(0,0).red(),255)
            self.assertEqual(prepare(image,label.region,2).pixelColor(0,0).red(),0)
            self.assertEqual(image.pixelColor(10,10).red(),120)
            label.reset()
            self.assertEqual(label.region,image.rect())
            with self.assertRaises(ValueError):prepare(image,QRect(-1,0,50,50),1)
        finally:label.close()
