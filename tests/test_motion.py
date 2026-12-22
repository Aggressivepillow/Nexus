import os
import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from sc_copilot.motion import Glide,Glides,Pacer,ease_in_out,ease_out


class GlideTests(unittest.TestCase):
    def test_arrives_without_overshoot_at_any_frame_rate(self):
        ends=[]
        for fps in (20,60,100):
            g=Glide(0.4);g.to(0,0);seen=[g.to(100,1/fps) for _ in range(round(0.2*fps))];ends.append(seen[-1])
            self.assertEqual(seen,sorted(seen));self.assertLess(max(seen),100)
            for _ in range(fps):last=g.to(100,1/fps)
            self.assertAlmostEqual(last,100,places=1)
        self.assertLess(max(ends)-min(ends),0.01)   # Same place after 0.2 s, whatever the frame rate.

    def test_heading_turns_the_short_way(self):
        g=Glide(0.4,wrap=360);g.to(350,0);path=[g.to(10,0.02) for _ in range(60)]
        self.assertTrue(all(v>=349.9 or v<=10.1 for v in path));self.assertAlmostEqual(path[-1],10,places=1)

    def test_first_value_snap_and_missing(self):
        g=Glide();self.assertEqual(g.to(42,0.016),42);self.assertEqual(g.to(7,0.016,snap=True),7)
        self.assertIsNone(g.to(None,0.016));self.assertEqual(g.to(5,0.016),5);self.assertIsNone(g.to(float('nan'),0.016))
        many=Glides();many('a',1,0);self.assertEqual(many('b',9,0.1),9);self.assertLess(many('a',2,0.01),2)

    def test_easing(self):
        for curve in (ease_out,ease_in_out):self.assertEqual((curve(-1),curve(0),curve(1),curve(2)),(0,0,1,1))


class PacerTests(unittest.TestCase):
    def run_frames(self,pacer,ms,count=200):
        for _ in range(count):interval=pacer.frame(ms)
        return interval

    def test_slows_down_and_recovers(self):
        p=Pacer();self.assertEqual(self.run_frames(p,2),16);self.assertEqual(self.run_frames(p,9),33);self.assertEqual(self.run_frames(p,30),50)
        self.assertEqual(self.run_frames(p,9),50);self.assertEqual(self.run_frames(p,6),33);self.assertEqual(self.run_frames(p,1),16)

    def test_one_slow_frame_changes_nothing(self):
        p=Pacer();self.run_frames(p,2);p.frame(150);self.assertEqual(self.run_frames(p,2,60),16)


@unittest.skipUnless(find_spec('PySide6'),'PySide6 not installed')
class QtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        from sc_copilot import motion_qt
        motion_qt.set_still(False);self.addCleanup(motion_qt.set_still,False);self.motion=motion_qt

    def tabs(self):
        from PySide6.QtWidgets import QWidget
        from sc_copilot.wheel_guard import ClickTabWidget
        tabs=ClickTabWidget()
        for name in 'ABC':tabs.addTab(QWidget(),name)
        tabs.resize(400,300);tabs.show();self.app.processEvents();self.addCleanup(tabs.close);return tabs

    def test_picked_tab_fades_and_program_switch_does_not(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        tabs=self.tabs();bar=tabs.tabBar();tabs.setCurrentIndex(1);self.assertFalse(tabs.page_fade.isVisible())
        QTest.mouseClick(bar,Qt.MouseButton.LeftButton,pos=bar.tabRect(2).center());self.assertEqual(tabs.currentIndex(),2);self.assertTrue(tabs.page_fade.isVisible());self.assertFalse(tabs.grab().isNull());tabs.page_fade.stop()
        QTest.keyClick(bar,Qt.Key.Key_Left);self.assertEqual(tabs.currentIndex(),1);self.assertTrue(tabs.page_fade.isVisible());tabs.page_fade.stop()
        self.motion.set_still(True);QTest.mouseClick(bar,Qt.MouseButton.LeftButton,pos=bar.tabRect(0).center());self.assertFalse(tabs.page_fade.isVisible());self.assertEqual(bar.line,bar.target())

    def test_hover_glow(self):
        from PySide6.QtWidgets import QPushButton
        b=QPushButton('Go');b.show();self.addCleanup(b.close);self.motion.hover(b,False);self.assertFalse(b.findChildren(self.motion.HoverGlow))
        self.motion.set_still(True);self.motion.hover(b,True);glow,=b.findChildren(self.motion.HoverGlow);self.assertEqual(glow.k,1.0);b.grab()
        self.motion.hover(b,False);self.assertEqual(glow.k,0.0);self.assertTrue(glow.isHidden())
        b.setEnabled(False);self.motion.hover(b,True);self.assertEqual(glow.k,0.0)

    def test_wheel_notches_add_up_and_stay_in_range(self):
        from PySide6.QtWidgets import QScrollBar
        bar=QScrollBar();bar.setRange(0,1000);bar.setSingleStep(20);self.motion.scroll(bar,-120);self.motion.scroll(bar,-120)
        glider,=bar.findChildren(self.motion.Scroller);self.assertEqual(glider.goal,2*20*self.app.wheelScrollLines());self.motion.scroll(bar,99999);self.assertEqual(glider.goal,0)

    def test_only_a_real_wheel_notch_glides_a_page(self):
        from PySide6.QtCore import QPoint,Qt
        from PySide6.QtWidgets import QScrollArea,QWidget
        from sc_copilot.wheel_guard import glide_page
        area=QScrollArea();page=QWidget();page.setMinimumHeight(2000);area.setWidget(page);area.resize(200,200);area.show();self.app.processEvents();self.addCleanup(area.close);accepted=[]
        def wheel(**kw):
            v={'spontaneous':True,'pixels':QPoint(),'keys':Qt.KeyboardModifier.NoModifier,'angle':-120,**kw}
            return SimpleNamespace(angleDelta=lambda:QPoint(0,v['angle']),pixelDelta=lambda:v['pixels'],spontaneous=lambda:v['spontaneous'],modifiers=lambda:v['keys'],accept=lambda:accepted.append(1))
        self.assertTrue(glide_page(area,wheel()));self.assertEqual(accepted,[1])
        for other in ({'spontaneous':False},{'pixels':QPoint(0,-9)},{'keys':Qt.KeyboardModifier.ControlModifier},{'angle':0}):self.assertFalse(glide_page(area,wheel(**other)))
        self.motion.set_still(True);self.assertFalse(glide_page(area,wheel()))

    def test_core_mark_follows_state_and_rests(self):
        from sc_copilot.core_mark_qt import STATES,CoreMark
        state=['rest'];said=[];now=[0.0];mark=CoreMark(lambda:state[0],said.append,clock=lambda:now[0])
        mark.check();self.assertEqual(said,[]);self.assertFalse(mark.timer.isActive())
        for key in ('listening','hearing','thinking','speaking'):
            state[0]=key;mark.check();self.assertTrue(mark.timer.isActive());now[0]+=0.05;mark.step();self.assertFalse(mark.grab().isNull())
        self.assertEqual(said,[STATES[k][0] for k in ('listening','hearing','thinking','speaking')])
        state[0]='rest';mark.check()
        for _ in range(60):now[0]+=0.05;mark.step()
        self.assertFalse(mark.timer.isActive());state[0]='nonsense';mark.check();self.assertEqual(mark.state,'rest')
        self.motion.set_still(True);state[0]='speaking';mark.check();self.assertFalse(mark.timer.isActive());self.assertEqual(mark.accessibleDescription(),'Speaking')

    def test_glance_tiles_show_values_at_once_and_settle(self):
        from sc_copilot.glance import readout
        from sc_copilot.glance_qt import GlanceStrip
        base={'ship_class':'X','shield_pct':90.0,'hull_pct':90.0,'hydrogen_fuel_pct':90.0,'quantum_fuel_pct':90.0};strip=GlanceStrip();strip.show_readout(readout('Receiving frames',base,True));strip.show();self.addCleanup(strip.close)
        strip.show_readout(readout('Receiving frames',{**base,'hull_pct':70.0},True));tile=strip.tiles['hull_pct']
        self.assertEqual((tile.value.text(),tile.gauge.value),('70%',90.0));self.assertTrue(strip.timer.isActive())
        for _ in range(60):tile.step(0.05,0.0)
        self.assertAlmostEqual(tile.gauge.value,70,places=1);self.assertFalse(tile.step(0.05,0.0));self.assertEqual((tile.ink,tile.fill),tile.colours())
        strip.show_readout(readout('Receiving frames',{**base,'hull_pct':5.0},True))
        for _ in range(60):self.assertTrue(tile.step(0.05,1.0))   # Critical keeps breathing.
        strip.still=True;strip.show_readout(readout('Receiving frames',base,True));self.assertEqual(tile.gauge.value,90.0);strip.step();self.assertFalse(strip.timer.isActive())

    def test_text_fits_and_colours_follow_the_limits(self):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QImage,QPainter
        from sc_copilot.live_displays_qt import fall_color,signed
        from sc_copilot.paint_qt import SEV_COLOR,text
        image=QImage(200,40,QImage.Format.Format_ARGB32);image.fill(0);p=QPainter(image);text(p,QRectF(50,0,60,40),'A very long ship name that cannot fit',30);p.end()
        self.assertFalse(any(image.pixelColor(x,y).alpha() for x in list(range(48))+list(range(114,200)) for y in range(40)))
        for value,name in ((100,'ok'),(60,'ok'),(50,'minor'),(35,'minor'),(20,'serious'),(15,'serious'),(5,'critical')):self.assertEqual(fall_color(value).name(),SEV_COLOR[name],value)
        self.assertEqual([signed(v,'°') for v in (-0.3,4.6,-1200)],['0°','+5°','-1,200°'])


if __name__=='__main__':unittest.main()
