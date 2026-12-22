import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.window_placement import first_run,fit,parse,preferred_screen,restore,serialize,valid_rect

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

    def test_first_run_prefers_upper_monitor(self):
        self.assertEqual(preferred_screen([MAIN,UPPER,SIDE],MAIN),UPPER)
        self.assertEqual(preferred_screen([MAIN,SIDE],MAIN),SIDE)
        self.assertEqual(preferred_screen([MAIN],MAIN),MAIN)
        self.assertIsNone(preferred_screen([],MAIN))
        x,y,w,h=first_run([MAIN,UPPER],MAIN)
        self.assertEqual((w,h),(1728,936));self.assertTrue(UPPER[1]<=y and y+h<=UPPER[1]+UPPER[3])
        self.assertIsNone(first_run([],None))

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
