import unittest
from sc_copilot.awareness import Event
from sc_copilot.game_state import LogState,compose
from sc_copilot.live_telemetry import LiveState

class GameStateTests(unittest.TestCase):
    def log(self,received=99,status='readable',process_received=95):
        return LogState(received,'StarCitizen.exe observed',process_received,status,1,'12345678','abcdef12',Event('login','success marker','2026-01-01T00:00:00Z'),98)

    def test_sources_and_historical_scope(self):
        state=compose(self.log(),('Receiving frames',{'ship_class':'Actual','shield_pct':80},99),{'ship':'Declared','location':'Area18'},now=100)
        self.assertEqual(state.get('ship_class').value,'Actual')
        self.assertEqual(state.get('declared_ship').value,'Declared')
        self.assertIsNone(state.get('location'))
        self.assertEqual(state.get('shield_pct').age,1)
        self.assertIn('not connection status',state.get('last_session_marker').scope)
        self.assertIn('build ID: 12345678',state.describe())

    def test_stale_and_unavailable_sources(self):
        state=compose(self.log(received=90),('Receiving frames',{'shield_pct':80},95),now=100)
        self.assertFalse(state.observations)
        state=compose(self.log(status='unavailable'),now=100)
        self.assertIsNone(state.get('build'))
        self.assertIsNotNone(state.get('process'))
        state=compose(self.log(process_received=70),now=100)
        self.assertIsNone(state.get('process'))

    def test_empty_and_invalid_frames_do_not_reuse_values(self):
        live=LiveState()
        live.update({'shield_pct':80},99)
        self.assertEqual(compose(telemetry=live.observation(),now=100).get('shield_pct').value,80)
        live.update({},100)
        self.assertIsNone(compose(telemetry=live.observation(),now=100).get('shield_pct'))
        live.update({'shield_pct':True,'hull_pct':float('nan'),'ship_class':'invalid ship'},100)
        self.assertFalse(compose(telemetry=live.observation(),now=100).observations)
        live.clear('Stopped')
        self.assertFalse(compose(telemetry=live.observation(),now=100).observations)
