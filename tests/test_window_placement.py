import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.window_placement import first_run,fit,is_wide,parse,preferred_screen,restore,serialize,valid_rect,with_title

MAIN=(0,0,2560,1400);UPPER=(320,-1080,1920,1040);SIDE=(2560,0,1920,1040)

class PlacementTests(unittest.TestCase):
    def test_parse_and_serialize_validate(self):
        self.assertEqual(parse(serialize((10,-1000,1200,800))),(10,-1000,1200,800))
        self.assertEqual(parse(['10','-1000','1200','800']),(10,-1000,1200,800))
        for raw in (None,'',[1,2,3],['a','1','1','1'],['1','1','0','5'],'1,1,1,99999999',[True,1,1,1],['１','1','1','1']):
            with self.subTest(raw=raw):self.assertIsNone(parse(raw))
        with self.assertRaises(ValueError):serialize((0,0,0,0))
        self.assertFalse(valid_rect([0,0,1,1]))

    def test_restore_keeps_spot_on_connected_monitor(self):
        self.assertEqual(restore((400,-1000,1600,900),[MAIN,UPPER]),(400,-1000,1600,900))

    def test_restore_rejects_unplugged_monitor(self):
        self.assertIsNone(restore((400,-1000,1600,900),[MAIN]))
        self.assertIsNone(restore((400,-1000,1600,900),[]))
        self.assertIsNone(restore(None,[MAIN]))

    def test_restore_fits_partly_visible_window(self):
        x,y,w,h=restore((2400,100,1600,900),[MAIN])
        self.assertEqual((x+w,w,h),(2560,1600,900))
        self.assertEqual(fit((0,0,5000,5000),MAIN),MAIN)
        self.assertEqual(fit((0,0,10,10),MAIN)[2:],(640,480))

    def test_title_bar_is_brought_back_onto_the_screen(self):
        # Reported 2026-12-31: the top of the window was cut off, so it could not be minimized.
        self.assertEqual(with_title((0,0,2560,1400),31,[MAIN]),(0,31,2560,1369))
        self.assertEqual(with_title((100,10,1200,800),31,[MAIN]),(100,31,1200,800))
        self.assertEqual(with_title((400,-1080,1200,800),31,[MAIN,UPPER]),(400,-1049,1200,800))
        self.assertEqual(with_title((5000,100,1200,800),31,[MAIN]),(1360,100,1200,800))   # its monitor was unplugged

    def test_title_bar_in_reach_is_left_alone(self):
        for rect in ((0,31,2560,1369),(-8,31,1296,1377),(100,300,1200,1300),(2400,100,1200,800)):   # filling, snapped, hanging off the bottom and the side
            with self.subTest(rect=rect):self.assertIsNone(with_title(rect,31,[MAIN]))
        self.assertIsNone(with_title((400,0,1200,800),31,[MAIN,(320,-1080,1920,1080)]))   # the bar shows on the monitor above
        self.assertIsNone(with_title((0,0,1200,800),0,[MAIN]));self.assertIsNone(with_title((0,0,1200,800),31,[]))

    def test_first_run_prefers_upper_monitor(self):
        self.assertEqual(preferred_screen([MAIN,UPPER,SIDE],MAIN),UPPER)
        self.assertEqual(preferred_screen([MAIN,SIDE],MAIN),SIDE)
        self.assertEqual(preferred_screen([MAIN],MAIN),MAIN)
        self.assertIsNone(preferred_screen([],MAIN))
        x,y,w,h=first_run([MAIN,UPPER],MAIN)
        self.assertEqual((w,h),(1728,936));self.assertTrue(UPPER[1]<=y and y+h<=UPPER[1]+UPPER[3])
        self.assertIsNone(first_run([],None))

    def test_wide_means_wide_and_low(self):
        for size in ((3440,1400),(2752,1110),(2293,920)):self.assertTrue(is_wide(*size),size)   # 3440 x 1440 at 100, 125 and 150%
        for size in ((980,720),(1728,936),(2560,1400),(1920,1040)):self.assertFalse(is_wide(*size),size)

@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class WindowPersistenceTests(unittest.TestCase):
    def test_glance_view_and_geometry_survive_restart(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            self.assertTrue(w.tabs.isVisibleTo(w));w.glance_view_button.setChecked(True)
            self.assertFalse(w.tabs.isVisibleTo(w));self.assertTrue(w.glance.large)
            self.assertIs(w.live_panel.parentWidget(),w.glance_spacer)   # The live display fills the space under the tiles.
            w.setGeometry(40,50,900,600);w.save_window_placement()
            w.set_glance_view(False);self.assertTrue(w.tabs.isVisibleTo(w));self.assertIs(w.deck_splitter.widget(0),w.live_panel);w.window_settings.setValue('glance_view','1');w.window_settings.sync()
            w.close();app.processEvents()
            again=desktop.Window()
            self.assertTrue(again.glance_view_button.isChecked());self.assertFalse(again.tabs.isVisibleTo(again))
            screens,_=again.window_screens()
            from sc_copilot.window_placement import restore
            g=again.geometry();self.assertEqual((g.x(),g.y(),g.width(),g.height()),restore((40,50,900,600),screens))
            again.window_settings.setValue('geometry','garbage');again.restore_window_placement()
            again.close();app.processEvents()

    def test_title_bar_stays_on_screen_on_start_and_after_maximizing(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window();sx,sy,sw,sh=w.window_screens()[0][0]
            w.window_settings.setValue('geometry',serialize((sx,sy,sw,sh)));w.restore_window_placement()
            self.assertEqual(w.geometry().y(),sy)   # the title bar would be above the screen
            # The offscreen screen of the tests moves a new window by itself, Windows does not: look at what Nexus asked for.
            with patch.object(w,'setGeometry',wraps=w.setGeometry) as placed:w.show()
            self.assertGreater(placed.call_args.args[1],sy);app.processEvents()
            self.assertGreater(w.geometry().y(),w.frameGeometry().y());self.assertGreaterEqual(w.frameGeometry().y(),sy)
            w.showMaximized();app.processEvents();w.showNormal();w.setGeometry(sx,sy,sw,sh)
            for _ in range(3):app.processEvents()
            self.assertGreaterEqual(w.frameGeometry().y(),sy)
            w.close();app.processEvents()

    def test_wide_window_puts_things_side_by_side_and_back(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window();w.show()
            splits=(w.deck_splitter,w.diagnostics_splitter,w.knowledge_splitter)
            def size(width,height):
                w.resize(width,height)
                for _ in range(3):app.processEvents()
            size(3440,1400)
            # Text panel off (the start): the displays have the window and the question box stays below them.
            self.assertFalse(w.output.isVisibleTo(w));self.assertTrue(w.question.isVisibleTo(w))
            self.assertEqual(w.deck_splitter.orientation(),Qt.Orientation.Vertical)
            w.side_text.button.click();size(3440,1400)
            self.assertEqual([s.orientation() for s in splits],[Qt.Orientation.Horizontal]*3)
            self.assertIs(w.controls.parentWidget(),w.glance)   # the buttons share the banner line
            w.set_glance_view(True);self.assertIs(w.controls.parentWidget(),w)
            self.assertEqual(w.main_layout.indexOf(w.controls),w.main_layout.indexOf(w.glance)+1)
            w.set_glance_view(False);self.assertIs(w.controls.parentWidget(),w.glance);self.assertTrue(w.glance_view_button.isVisible())
            self.assertIs(w.deck_splitter.widget(0),w.live_panel)
            self.assertGreater(w.deck_splitter.sizes()[0],w.deck_splitter.sizes()[1])
            size(1280,860)
            # The side by side layout must not stop the window from being made narrow. Some test fonts need more than 1280 anyway.
            self.assertEqual(w.width(),max(1280,w.minimumSizeHint().width()))
            size(3440,1400);size(800,860);self.assertEqual(w.width(),max(800,w.minimumSizeHint().width()))
            self.assertEqual([s.orientation() for s in splits],[Qt.Orientation.Vertical]*3)
            self.assertIs(w.controls.parentWidget(),w)
            w.close();app.processEvents()

    def test_live_glance_uses_snapshot(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            w.live_state.update({'ship_class':'Aegis Gladius','shield_pct':10.0},now=100.0);w.update_glance(now=101.0)
            self.assertEqual(w.glance.badge.text(),'CRITICAL');self.assertIn('Aegis Gladius',w.live_deck_status.text())
            w.update_glance(now=110.0);self.assertEqual(w.glance.badge.text(),'NO SIGNAL')
            w.stop_live_telemetry();self.assertEqual(w.glance.badge.text(),'OFF')
            w.close();app.processEvents()

    def test_glance_size_steps_are_remembered(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            self.assertFalse(w.glance_larger.isVisibleTo(w));w.set_glance_view(True);self.assertTrue(w.glance_larger.isVisibleTo(w))
            w.step_glance_size(1);w.step_glance_size(1);self.assertEqual(w.glance.scale,1.5);w.window_settings.sync()
            # The same by voice or typed (play-test P02): works without window focus and never reaches the game action path.
            said=lambda text:w.conversation_command(text,'voice')[0]
            on=w.glance_view_button.isChecked()
            said('normal view');self.assertFalse(w.glance_view_button.isChecked());self.assertIn('already off',said('normal view'))
            self.assertIn('Glance view on',said('glance view'));self.assertTrue(w.glance_view_button.isChecked())
            self.assertIn('175%',said('make the tiles bigger'));said('bigger tiles');self.assertIn('largest',said('bigger tiles'))
            said('smaller tiles');self.assertIn('150%',said('make the tiles smaller'));w.glance_view_button.setChecked(on);w.window_settings.sync()
            w.close();app.processEvents()
            again=desktop.Window();self.assertEqual(again.glance.scale,1.5)
            again.window_settings.setValue('glance_scale','99');again.restore_window_placement();self.assertEqual(again.glance.scale,1.5)
            again.close();app.processEvents()

    def test_review_events_explains_when_tracking_is_off(self):
        # P11: the button jumped to the Command deck with "not enabled"; now it explains on Operations and turns tracking on.
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window();w.tabs.setCurrentIndex(1)
            w.review_gameplay_events()
            self.assertEqual(w.tabs.currentIndex(),1);self.assertTrue(w.gameplay_events.isChecked());self.assertIn('connect official game telemetry',w.live_status.text())
            w.live_worker=object()   # stands in for a running connection
            w.review_gameplay_events();self.assertTrue(w.live_state.gameplay_events_enabled());self.assertIn('It is on now',w.live_status.text())
            w.live_worker=None;w.review_gameplay_events()
            self.assertEqual(w.tabs.currentIndex(),0);self.assertIn('gameplay event receipts',w.output.toPlainText())
            w.close();app.processEvents()

if __name__=='__main__':unittest.main()
