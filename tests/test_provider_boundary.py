import unittest
from sc_copilot.telemetry_provider import Observation,open_provider,provider_status,capability_report

class ProviderBoundaryTests(unittest.TestCase):
    def test_offline_only(self):
        frame=Observation('fixture',{'shield_pct':30},1)
        replay=open_provider('replay',[frame])
        self.assertIs(replay.poll(),frame)
        self.assertIsNone(replay.poll())
        for mode in ('live','manual','unknown'):
            with self.assertRaises(PermissionError):open_provider(mode)
        self.assertFalse(next(p for p in provider_status() if p.mode=='live').available)
        self.assertIn('blocked',capability_report())
