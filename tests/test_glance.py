import importlib.util
import os
import unittest
from sc_copilot.glance import LEVELS,TILES,WORDS,readout,percent_level,DEFAULT_LIMITS

BASE={'ship_class':'Drake Cutlass Black','shield_pct':86.0,'hull_pct':100.0,'hydrogen_fuel_pct':72.0,'quantum_fuel_pct':64.0}

class GlanceTests(unittest.TestCase):
    def test_not_connected_and_stale(self):
        r=readout('Not connected',{},False)
        self.assertEqual((r.level,r.word),('off','OFF'));self.assertIn('Not connected',r.headline)
        self.assertEqual([t.key for t in r.tiles],[k for k,_ in TILES]);self.assertTrue(all(t.value=='—' for t in r.tiles))
        r=readout('Receiving frames',{},False)
        self.assertEqual((r.level,r.word),('stale','NO SIGNAL'));self.assertIn('No fresh telemetry',r.headline)
        self.assertEqual(readout(None,BASE,False).level,'off')

    def test_nominal(self):
        r=readout('Receiving frames',BASE,True)
        self.assertEqual(r.level,'ok');self.assertEqual(r.ship,'Drake Cutlass Black')
        self.assertEqual([t.value for t in r.tiles],['86%','100%','72%','64%'])
        self.assertIn('all monitored systems nominal',r.headline);self.assertEqual(r.warnings,())

    def test_thresholds_follow_user_limits(self):
        self.assertEqual(percent_level('shield_pct',DEFAULT_LIMITS['shield_pct']+1,{}),'ok')
        self.assertEqual(percent_level('shield_pct',DEFAULT_LIMITS['shield_pct'],{}),'caution')
        self.assertEqual(percent_level('shield_pct',DEFAULT_LIMITS['shield_pct']/2,{}),'critical')
        self.assertEqual(percent_level('hull_pct',70,{'hull_pct':80}),'caution')
        self.assertEqual(percent_level('quantum_fuel_pct',15,{}),'caution');self.assertEqual(percent_level('quantum_fuel_pct',10,{}),'critical')
        r=readout('Receiving frames',{**BASE,'shield_pct':40.0},True,{'shield_pct':50,'hull_pct':50,'hydrogen_fuel_pct':20,'quantum_fuel_pct':20})
        self.assertEqual(r.level,'caution');self.assertIn('Shields 40%',r.headline)

    def test_warning_lights_and_worst_level(self):
        r=readout('Receiving frames',{**BASE,'warning_cooling':'ANNUNCIATOR_STATE_MINOR_ON'},True)
        self.assertEqual((r.level,r.warnings),('caution',(('cooling','caution'),)));self.assertIn('COOLING',r.headline)
        r=readout('Receiving frames',{**BASE,'warning_cooling':'ANNUNCIATOR_STATE_MINOR_ON','warning_missile':'ANNUNCIATOR_STATE_MINOR_FLASHING'},True)
        self.assertEqual(r.level,'critical');self.assertEqual(r.warnings[0],('missile','critical'))
        r=readout('Receiving frames',{**BASE,'warning_power':'ANNUNCIATOR_STATE_NOMINAL','warning_radar':'ANNUNCIATOR_STATE_OFF'},True)
        self.assertEqual(r.level,'ok')
        many={**BASE,**{'warning_'+n:'ANNUNCIATOR_STATE_MAJOR_ON' for n in ('power','weapons','thrusters','shields','cooling','radar')}}
        self.assertIn('+2 more',readout('Receiving frames',many,True).headline)

    def test_untrusted_values_are_bounded(self):
        r=readout('Receiving frames',{'ship_class':'X'*500,'shield_pct':float('nan'),'hull_pct':True,'hydrogen_fuel_pct':150,'quantum_fuel_pct':'50'},True)
        self.assertEqual(len(r.ship),60);self.assertTrue(all(t.value=='—' and t.level=='off' for t in r.tiles));self.assertEqual(r.level,'ok')
        self.assertEqual(readout('Receiving frames',{'environment_breathable':True},True).ship,'On foot')
        self.assertEqual(set(WORDS),set(LEVELS))

@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class GlanceStripTests(unittest.TestCase):
    def test_strip_renders_levels_with_words(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot.glance_qt import GlanceStrip
        app=QApplication.instance() or QApplication([])
        strip=GlanceStrip();self.assertEqual(strip.badge.text(),'OFF')
        strip.show_readout(readout('Receiving frames',{**BASE,'shield_pct':6.0,'warning_missile':'ANNUNCIATOR_STATE_MAJOR_ON'},True))
        self.assertEqual(strip.badge.text(),'CRITICAL');self.assertEqual(strip.tiles['shield_pct'].value.text(),'6%')
        self.assertEqual(strip.tiles['shield_pct'].word.text(),'CRITICAL');self.assertEqual(strip.tiles['hull_pct'].level,'ok')
        self.assertEqual(strip.lights.value.text(),'MISSILE');self.assertIn('MISSILE',strip.accessibleDescription())
        strip.set_large(True);self.assertIn('font-size: 44px',strip.tiles['hull_pct'].value.styleSheet())
        strip.show_readout(readout('Receiving frames',BASE,True));self.assertEqual(strip.lights.value.text(),'None')

if __name__=='__main__':unittest.main()
