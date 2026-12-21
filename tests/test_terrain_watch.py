"""Automatic pull-up and collision callouts (play-test 2026-12-21). Synthetic telemetry only; not flown."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot.terrain_watch import DOWN, NEAR_REPEAT, PULL_REPEAT, TerrainWatch

UP='VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED'
PROX='ANNUNCIATOR_STATE_MAJOR_FLASHING'


def frame(height,vs=0,speed=150,gear=UP,**extra):
    return {'landed':False,'altitude_raw':height+900,'radar_altitude_raw':height,'vertical_speed_indicator_raw':vs,'speed_raw':speed,'landing_gear':gear,**extra}


def fly(watch,heights,start=100.0,step=.25,**kw):
    return [watch.update(frame(h,**kw),start+i*step) for i,h in enumerate(heights)]


class TerrainTests(unittest.TestCase):
    def test_dive_calls_pull_up_and_repeats_while_it_lasts(self):
        said=fly(TerrainWatch(),[380-25*i/1 for i in range(8)],vs=-100)
        self.assertEqual([i for i,s in enumerate(said) if s],[1]);self.assertEqual(said[1],'Pull up! Pull up!')
        w=TerrainWatch();times=[i*.25 for i in range(40) if w.update(frame(100,vs=-60),100+i*.25)]
        self.assertGreaterEqual(len(times),2);self.assertGreaterEqual(times[1]-times[0],PULL_REPEAT)

    def test_rising_ground_in_level_flight(self):
        self.assertTrue(any(fly(TerrainWatch(),[300-20*i for i in range(12)],vs=0)))

    def test_normal_flight_and_landing_stay_quiet(self):
        self.assertFalse(any(fly(TerrainWatch(),[900-10*i for i in range(12)],vs=-40)))            # plenty of room
        self.assertFalse(any(fly(TerrainWatch(),[60-2*i for i in range(20)],vs=-8,speed=20,gear=DOWN)))   # normal touchdown
        self.assertTrue(any(fly(TerrainWatch(),[60-5*i for i in range(8)],vs=-25,speed=30,gear=DOWN)))    # far too fast
        self.assertFalse(any(fly(TerrainWatch(),[400,400,60,400,400],vs=0,speed=20)))                # one odd reading
        self.assertFalse(any(fly(TerrainWatch(),[50]*8,vs=0)))                                       # low and level

    def test_needs_a_planet_and_flight(self):
        for change in ({'altitude_raw':None},{'landed':True},{'landed':None},{'qt_state':'traveling'}):
            w=TerrainWatch()
            self.assertFalse(any(w.update({**frame(50,vs=-80),**change},100+i*.25) for i in range(6)),change)
        w=TerrainWatch();self.assertIsNone(w.update({},100));self.assertIsNone(w.update(None,100));self.assertIsNone(w.update(frame(float('nan')),100))

    def test_proximity_light_once_until_it_clears(self):
        w=TerrainWatch();space={'landed':False,'speed_raw':200,'warning_proximity':PROX}
        self.assertEqual(w.update(space,100),'Collision warning!')
        self.assertIsNone(w.update(space,100+NEAR_REPEAT+5))                        # still the same warning
        dark={**space,'warning_proximity':'ANNUNCIATOR_STATE_NOMINAL'}
        self.assertIsNone(w.update(dark,130));self.assertEqual(w.update(space,131),'Collision warning!')
        w=TerrainWatch();hangar={**space,'speed_raw':5}                              # play-test: moving around in the hangar
        self.assertIn('Proximity warning',w.update(hangar,100));self.assertIsNone(w.update({**dark,'speed_raw':5},104))
        self.assertIsNone(w.update(hangar,105));self.assertIn('Proximity',w.update(hangar,121))
        self.assertIsNone(TerrainWatch().update({**space,'speed_raw':0},100))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopTerrainTests(unittest.TestCase):
    def test_callout_is_shown_and_spoken_without_the_flight_warnings_window(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d,patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            try:
                w.speak_alerts.setChecked(True);w.can_speak_notice()     # uses up the ordinary notice cooldown
                with patch.object(w.live_state,'snapshot',return_value=('ok',frame(60,vs=-60),True)),patch.object(w,'speak') as speak:
                    w.terrain_tick();w.terrain_tick()
                    speak.assert_called_once_with('Pull up! Pull up!')
                    self.assertIn('Flight warning: Pull up!',w.output.toPlainText())
                    w.terrain_watch.reset();w.speak_alerts.setChecked(False);w.terrain_tick();w.terrain_tick()
                    speak.assert_called_once()
                # Combat callouts are on without ticking anything, and the choice is remembered (Arena Commander report 2026-12-21).
                self.assertTrue(w.combat_alerts.isChecked());w.speak_alerts.setChecked(True);w.set_combat_callouts(True)
                shot={'ship_class':'AEGS_Gladius','shield_pct':80,'hull_pct':100,'warning_missile':PROX,'decoy_amount':5}
                w.live_state.update(shot)
                with patch.object(w,'speak') as speak:
                    self.assertTrue(w.combat_tick());speak.assert_called_once_with('Missile warning. 5 flares reported.')
                    self.assertFalse(w.combat_tick())
                w.combat_alerts.setChecked(False)
                self.assertFalse(desktop.load(w.settings_path)['combat_callouts']);self.assertIsNone(w.live_state.combat_tracker)
            finally:w.close();app.processEvents()


if __name__=='__main__':unittest.main()
