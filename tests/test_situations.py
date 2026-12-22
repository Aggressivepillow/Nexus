import os
import tempfile
import unittest
from importlib.util import find_spec
from unittest.mock import patch
from sc_copilot.glance import readout
from sc_copilot.live_telemetry import LiveState
from sc_copilot.situations import (AUTO,FIXED,MODES,PINS,SCENE_TILES,SHIP_TILES,Follower,mode_request,mode_title,reading,
                                   scene_of,ship_shape,shown,tab,tiles)

SHIP={'ship_class':'ANVL_Arrow','speed_raw':120.0,'hull_pct':90.0,'shield_pct':80.0,'hydrogen_fuel_pct':70.0,'quantum_fuel_pct':60.0}
DOWN='VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED'
FOOT={'actor_locomotion':'ACTOR_LOCOMOTION_STATE_ON_FOOT','actor_health_current':90.0,'actor_health_max':100.0,'actor_oxygen_current':95.0,'actor_oxygen_max':100.0,
      'actor_hunger_current':5.0,'actor_hunger_max':100.0,'actor_thirst_current':60.0,'actor_thirst_max':100.0}
HIT={**SHIP,'warning_hit':'ANNUNCIATOR_STATE_MAJOR_ON','shield_front_pct':90.0,'shield_back_pct':20.0,'shield_left_pct':80.0,'shield_right_pct':70.0,'decoy_amount':24,'noise_amount':6}


class SceneTests(unittest.TestCase):
    def test_scene_of(self):
        for values,scene in (({},'offline'),(SHIP,'flight'),({**SHIP,'landing_gear':DOWN},'landing'),({**SHIP,'landed':True,'landing_gear':DOWN},'landed'),
                             ({**SHIP,'landed':True,'location_names':('Stanton','Hangar 04')},'hangar'),({**SHIP,'vehicle_type':'ground'},'ground'),
                             ({**SHIP,'vehicle_type':'gravlev'},'ground'),(FOOT,'on_foot'),(HIT,'combat'),({**SHIP,'operator_mode':'mining'},'mining'),
                             ({**SHIP,'qt_state':'aligning'},'quantum'),({**SHIP,'operator_mode':'quantum_navigation','landed':True},'landed')):
            self.assertEqual(scene_of(values),scene,values)
        self.assertEqual(scene_of(SHIP,'dead'),'dead')
        self.assertEqual([tab(s) for s in ('hangar','landing','ground','eva','salvage','quantum')],['ship','ship','ship','body','tools','quantum'])
        for scene in (*SCENE_TILES,'flight','scanning','offline'):self.assertEqual(len(set(tiles(scene))),4,scene)

    def feed(self,follower,scene,start,seconds):
        for i in range(int(seconds*4)+1):shown_scene=follower.update(scene,start+i/4)
        return shown_scene

    def test_danger_is_instant_and_combat_lingers(self):
        f=Follower();self.assertEqual(f.update('flight',0),'flight')
        self.assertEqual(f.update('combat',0.25),'combat')
        self.assertEqual(self.feed(f,'flight',0.5,7),'combat')
        self.assertEqual(f.update('combat',7.75),'combat');self.assertEqual(self.feed(f,'flight',8,7),'combat')   # A new hit restarts it.
        self.assertEqual(self.feed(f,'flight',15.25,1),'flight')
        self.assertEqual(f.update('dead',17),'dead')

    def test_flicker_never_switches(self):
        f=Follower();f.update('flight',0);seen=set()
        for i in range(1,200):seen.add(f.update(('landing','flight')[i%2],i/4))
        self.assertEqual(seen,{'flight'})
        f=Follower();f.update('flight',0);changes=0;last='flight'   # Hits while the drive aligns on and off: one switch each at most.
        for i in range(1,200):
            now=f.update(('combat','quantum')[i%2],i/4);changes+=now!=last;last=now
        self.assertLessEqual(changes,2)
        f=Follower();f.update('combat',0);seen=set()   # Several scenes in turn after a fight: one steady switch, not a wobble.
        for i in range(1,60):seen.add(f.update(('landing','flight','landed')[i%3],i/4))
        self.assertEqual(seen,{'combat'})

    def test_leaving_the_seat_and_gaps(self):
        f=Follower();f.update('combat',0);self.assertEqual(self.feed(f,'on_foot',0.25,1),'on_foot')
        self.assertEqual(f.update('flight',20),'flight')   # After a gap in telemetry the new scene applies at once.
        f.reset();self.assertIsNone(f.current)

    def test_live_state_follows(self):
        state=LiveState();self.assertIsNone(state.scene());state.update(HIT,10);self.assertEqual(state.live_view(10).scene,'combat')
        state.update(SHIP,10.25);view=state.live_view(10.3);self.assertEqual((view.activity,view.scene,view.tab,view.label),('flight','combat','ship','Combat'))
        self.assertEqual(state.live_view(20).scene,'offline');state.clear('stopped');self.assertIsNone(state.scene())

    def test_modes(self):
        self.assertEqual((shown(AUTO,'combat'),shown('mining','combat'),shown(FIXED,'combat'),shown(AUTO,None)),('combat','mining','flight','flight'))
        self.assertEqual(len({mode_title(m) for m in MODES}),len(MODES))

    def test_spoken_modes(self):
        from sc_copilot.copilot_voice import wake_command
        for text,mode in (('Combat view','combat'),('Nexus, pin the landing view','landing'),('switch to the quantum view','quantum'),('hangar view','landed'),
                          ('on foot view','on_foot'),('automatic view','auto'),('unpin the view','auto'),("follow what I'm doing",'auto'),('fixed tiles','fixed'),('stop switching views','fixed')):
            self.assertEqual(mode_request(text),mode,text);self.assertEqual(wake_command(text),'view',text)
        for text in ('mining mode','combat','stop mining mode','landing gear down','third person view','combat power','what is combat view','glance view','x'*81,None):
            self.assertIsNone(mode_request(text),text)

    def test_ship_shape(self):
        for role,shape in (('Light Fighter','fighter'),('Medium Freight','hauler'),('Heavy Mining','industrial'),('Expedition',None),(None,None)):
            self.assertEqual(ship_shape({'role':role}),shape)
        self.assertIsNone(ship_shape(None))


class TileTests(unittest.TestCase):
    def shown(self,scene,values):return {t.key:(t.label,t.value,t.level) for t in readout('Receiving frames',values,True,scene=scene).tiles}

    def test_scene_tiles(self):
        combat=self.shown('combat',HIT)
        self.assertEqual(combat['weak_side'],('Weakest side','Back 20%','caution'));self.assertEqual(combat['countermeasures'][1:],('24 / 6','info'))
        self.assertEqual(self.shown('combat',{**HIT,'decoy_amount':0})['countermeasures'][2],'caution')
        landing=self.shown('landing',{**SHIP,'altitude_raw':900.0,'radar_altitude_raw':85.0,'vertical_speed_indicator_raw':-4.0,'landing_gear':DOWN})
        self.assertEqual([v[1] for v in landing.values()],['120 m/s','85 m','-4 m/s','Down'])
        self.assertEqual(self.shown('landing',{**SHIP,'radar_altitude_raw':0.0})['height'][1],'—')   # No altitude in space.
        self.assertEqual(self.shown('quantum',{**SHIP,'qt_state':'aligning','qt_spool_pct':40.0})['qt_progress'][:2],('Spool','40%'))
        self.assertEqual(self.shown('quantum',{**SHIP,'qt_state':'traveling','qt_eta_s':75.0,'qt_remaining_km':2.5e6})['qt_progress'][:2],('Time left','1:15'))
        self.assertEqual(self.shown('landed',{**SHIP,'door_open_state':'DOOR_OPEN_STATE_OPENED'})['doors'][1],'Open')
        self.assertEqual(self.shown('eva',{'actor_heart_rate_raw':88.0,'actor_body_temperature_current':36.6})['heart'][1],'88 bpm')
        for scene in SCENE_TILES:   # Nothing reported: dashes, never a made-up value.
            self.assertTrue(all(t.value=='—' and t.level=='off' for t in readout('Receiving frames',{'crime_stat':0},True,scene=scene).tiles),scene)
            self.assertEqual([t.key for t in readout('Not connected',{},False,scene=scene).tiles],list(SCENE_TILES[scene]))
        with self.assertRaises(ValueError):reading('nope',{},None)

    def test_banner_still_watches_what_a_scene_hides(self):
        r=readout('Receiving frames',{**SHIP,'shield_pct':5.0,'qt_state':'traveling'},True,scene='quantum')
        self.assertNotIn('shield_pct',[t.key for t in r.tiles]);self.assertEqual(r.level,'critical');self.assertIn('Shields 5%',r.headline)
        r=readout('Receiving frames',FOOT,True,scene='on_foot');self.assertEqual(r.level,'ok')   # Low food shows on its tile only.
        self.assertEqual({t.key:t.level for t in r.tiles}['hunger'],'caution')
        r=readout('Receiving frames',{**FOOT,'actor_oxygen_current':15.0},True,scene='on_foot');self.assertEqual(r.level,'critical')


@unittest.skipUnless(find_spec('PySide6'),'PySide6 not installed')
class QtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def test_strip_swaps_and_fades(self):
        from sc_copilot.glance_qt import GlanceStrip
        strip=GlanceStrip();strip.resize(1200,200);strip.show();self.app.processEvents()
        strip.show_readout(readout('Receiving frames',SHIP,True));self.assertFalse(strip.fade.isVisible())
        strip.show_readout(readout('Receiving frames',HIT,True,scene='combat'))
        self.assertTrue(strip.fade.isVisible());self.assertEqual(strip.tiles['weak_side'].value.text(),'Back 20%')
        self.assertEqual(strip.tiles['weak_side'].label.text(),'Weakest side');self.assertEqual(strip.tiles['countermeasures'].word.text(),'')
        self.assertFalse(strip.grab().toImage().isNull());strip.fade.clock=lambda:strip.fade.started+1;strip.fade.step()
        self.assertFalse(strip.fade.isVisible());self.assertFalse(strip.fade.timer.isActive())
        strip.still=True;strip.show_readout(readout('Receiving frames',FOOT,True,scene='on_foot'));self.assertFalse(strip.fade.isVisible())
        strip.close()

    def panel(self,mode):
        from sc_copilot.live_displays_qt import LiveDisplaysPanel
        state=LiveState();clock=[100.0];panel=LiveDisplaysPanel(state,clock=lambda:clock[0],mode=lambda:tuple(mode));panel.resize(900,600);panel.show();panel.timer.stop()
        def step(values,at):clock[0]=at;state.update(values,at);panel.tick();return panel.tabs.currentIndex()
        return panel,step

    def test_panel_pin_fixed_and_fade(self):
        mode=[AUTO,False];panel,step=self.panel(mode);self.assertEqual(step(SHIP,100),0);self.assertFalse(panel.fade.isVisible())
        self.assertEqual(step({**SHIP,'qt_state':'traveling'},100.25),1);self.assertTrue(panel.fade.isVisible());panel.grab();panel.fade.stop()
        mode[0]='mining';self.assertEqual(step({**SHIP,'qt_state':'traveling'},100.5),4);self.assertEqual(step(HIT,103),4)
        mode[0]=FIXED;self.assertEqual(step(FOOT,110),4)
        mode[0]=AUTO;self.assertEqual(step(FOOT,110.25),2);panel.close()

    def test_new_ship_fades_and_every_scene_paints(self):
        panel,step=self.panel([AUTO,False]);step(SHIP,100);step({**SHIP,'ship_class':'DRAK_Cutlass'},100.25)
        self.assertTrue(panel.fade.isVisible());panel.fade.stop()
        for i,values in enumerate(({**SHIP,'landing_gear':DOWN},{**SHIP,'landed':True},{**SHIP,'landed':True,'location_names':('Hangar 1',)},{**SHIP,'vehicle_type':'ground'})):
            step(values,200+i*10);self.assertFalse(panel.grab().toImage().isNull())
        for shape in ('fighter','hauler','industrial'):panel.views['ship'].shape=shape;self.assertFalse(panel.views['ship'].grab().toImage().isNull())
        panel.close()

    def test_reduced_motion(self):
        from sc_copilot.live_displays_qt import STILL_MS
        from sc_copilot import motion_qt
        panel,step=self.panel([AUTO,True]);step(SHIP,100);step({**SHIP,'qt_state':'traveling'},100.25)
        self.assertFalse(panel.fade.isVisible());self.assertEqual(panel.timer.interval(),STILL_MS)
        ship=panel.views['quantum'];a=ship.grab().toImage();step({**SHIP,'qt_state':'traveling'},100.6);self.assertEqual(a,ship.grab().toImage())   # Nothing moves.
        panel.close()
        with patch.object(motion_qt,'windows_animations',return_value=False):
            self.assertEqual([motion_qt.reduced(m) for m in ('windows','full','reduced',None)],[True,False,True,True])

    def test_window_controls_are_saved(self):
        from pathlib import Path
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QHBoxLayout,QWidget
        from sc_copilot.desktop import Window
        class Stub(QWidget):
            build_display_controls=Window.build_display_controls;apply_display_controls=Window.apply_display_controls;view_command=Window.view_command
            def __init__(self,path):
                super().__init__();self.window_settings=QSettings(path,QSettings.Format.IniFormat);self.glance=type('G',(),{'still':False})();self.updates=0
                self.build_display_controls(QHBoxLayout(self))
            def update_glance(self):self.updates+=1
        from sc_copilot import motion_qt
        # The host's own Windows setting must not decide the result (it is off on Windows Server).
        with tempfile.TemporaryDirectory() as folder,patch.object(motion_qt,'windows_animations',return_value=True) as windows:
            path=str(Path(folder)/'window.ini');window=Stub(path);self.assertEqual((window.display_mode,window.still),(AUTO,False))
            self.assertIn('Landing view pinned',window.view_command('landing view'));self.assertEqual(window.display_mode,'landing');self.assertEqual(window.updates,1)
            window.motion_box.setCurrentIndex(window.motion_box.findData('reduced'));self.assertTrue(window.still and window.glance.still);window.window_settings.sync()
            again=Stub(path);self.assertEqual((again.display_mode,again.still),('landing',True))
            self.assertIn('follow',again.view_command('automatic view'));self.assertEqual(again.display_mode,AUTO)
            again.window_settings.setValue('display_mode','junk');self.assertEqual(Stub(path).display_mode,AUTO)
            again.motion_box.setCurrentIndex(again.motion_box.findData('windows'));self.assertFalse(again.still)
            windows.return_value=False;self.assertTrue(Stub(path).still)   # Match Windows with Animation effects off.
            for w in (window,again):w.window_settings.sync()


if __name__=='__main__':
    unittest.main()
