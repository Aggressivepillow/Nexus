import math
import os
import struct
import unittest
from importlib.util import find_spec
from sc_copilot import hull_schematic as hull


class Schematics(unittest.TestCase):
    def test_dimensions_and_geometry(self):
        for attrs in ({'role':'Medical'}, {'is_vehicle':True}, {'is_gravlev':True},
                      {'is_power_suit':True},{'career':'Industrial'},{'career':'Exploration'},{}):
            model=hull.build(dict(attrs,dimension={'length':60,'width':44,'height':15}))
            self.assertTrue(model['schematic'])
            self.assertEqual(len(model['parts']),len(model['draws']))
            points=[]
            for mesh in model['meshes'].values():
                xyz=list(struct.iter_unpack('<fff',mesh['position'][0]))
                points.extend(xyz)
                self.assertTrue(all(0<=i<len(xyz) for i, in struct.iter_unpack('<I',mesh['indices'][0])))
                self.assertTrue(all(math.isclose(math.hypot(*n),1,abs_tol=1e-5) for n in struct.iter_unpack('<fff',mesh['normal'][0])))
            self.assertEqual(tuple(map(min,zip(*points))),(-22,-7.5,-30))
            self.assertEqual(tuple(map(max,zip(*points))),(22,7.5,30))

    def test_no_invented_measurements(self):
        data={'length':0,'width':0,'height':0}
        self.assertEqual(hull.dimensions({'class_name':'ARGO_MOTH','dimension':data}),(45,25.75,15))
        for value in [None,True,float('nan'),-3,0,1000000]:
            with self.assertRaises(ValueError):
                hull.build({'dimension':dict(data,length=value,width=3,height=2)})


@unittest.skipUnless(find_spec('PySide6'),'Qt unavailable')
class Charts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def test_system_selection_and_paint(self):
        from sc_copilot.atlas_qt import Atlas
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        atlas=Atlas();self.addCleanup(atlas.deleteLater)
        atlas.resize(1024,720);atlas.show();self.app.processEvents()
        for system,count,example in (('Nyx',20,'Levski'),('Pyro',172,'Bloom'),('Stanton',36,'Daymar')):
            atlas.system.setCurrentText(system)
            self.assertEqual(atlas.a.count(),count)
            self.assertGreaterEqual(atlas.z.findText(example),0)
            self.assertNotIn('Levski',atlas.chart.locations if system!='Nyx' else {})
            self.assertEqual(len(atlas.chart.pair),2)
            self.assertFalse(atlas.chart.grab().isNull())
            self.assertEqual(len(atlas.chart.anchors),count)
            atlas.z.setCurrentText(atlas.a.currentText())
            self.assertEqual(atlas.info.text(),'0 km')
            atlas.z.setEditText('not a point')
            self.assertEqual(atlas.chart.pair,())
            for i in range(1,atlas.focus.count()):
                atlas.focus.setCurrentIndex(i);atlas.chart.grab()
                self.assertIn(atlas.focus.currentText(),atlas.chart.anchors)
        atlas.focus.setCurrentIndex(0);atlas.chart.grab()
        QTest.mouseClick(atlas.chart,Qt.LeftButton,pos=atlas.chart.anchors['Crusader'].toPoint())
        self.assertEqual(atlas.z.currentText(),'Crusader')
        self.assertEqual(atlas.a.currentText(),'Hurston')

    def test_live_does_not_connect_on_open(self):
        from sc_copilot.hangar_qt import Hangar
        from unittest.mock import Mock
        tabs=Hangar(Mock());self.addCleanup(tabs.deleteLater)
        self.assertIs(tabs.currentWidget(),tabs.fit)
        tabs.setCurrentWidget(tabs.live)
        self.assertIsNone(tabs.live.browser)
        tabs.live.stop()
