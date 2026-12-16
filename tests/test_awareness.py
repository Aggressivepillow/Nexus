import tempfile
import unittest
from pathlib import Path
from sc_copilot.awareness import parse_line, notification
from fixture_log_reader import LogMonitor
STAMP='<2026-12-13T10:00:00.000Z> '
class AwarenessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'Game.log'; self.path.write_text(''); self.mon=LogMonitor(self.path)
    def tearDown(self): self.tmp.cleanup()
    def append(self,body):
        with self.path.open('a') as f:f.write(STAMP+body+'\n')
    def test_build_and_privacy(self):
        self.append('[CIG] build_version[12345678]'); self.append('secret token=secretXYZ'); self.assertEqual(self.mon.poll(),[])
        self.assertIn('12345678',self.mon.summary()); self.assertNotIn('secretXYZ',self.mon.summary()); self.assertIn('shields, fuel',self.mon.summary())
    def test_new_event_once(self):
        self.mon.poll(); self.append('[Notice] <Remote Disconnect> cause=30000 user=private'); events=self.mon.poll(); self.assertEqual(len(events),1); self.assertIn('30000',notification(events[0])); self.assertNotIn('private',self.mon.summary()); self.assertEqual(self.mon.poll(),[])
    def test_partial(self):
        self.mon.poll(); self.path.write_text(STAMP+'[CIG] build_version[123'); self.assertEqual(self.mon.poll(),[])
        with self.path.open('a') as f:f.write('45678]\n')
        self.assertEqual(self.mon.poll()[0].value,'12345678')
    def test_rotation(self):
        self.append('[CIG] build_version[12345678]'); self.mon.poll(); self.path.write_text(STAMP+'[CIG] build_version[87654321]\n'); events=self.mon.poll(); self.assertEqual(self.mon.build,'87654321'); self.assertEqual(events[0].value,'87654321'); self.assertNotIn('12345678',self.mon.summary())
    def test_unavailable(self):
        self.append('[CIG] build_version[12345678]'); self.mon.poll(); self.path.unlink(); self.mon.poll(); self.assertIn('unavailable',self.mon.summary()); self.assertNotIn('12345678',self.mon.summary())
    def test_version_id(self): self.assertEqual(parse_line(STAMP+'[Notice] <Game Version> Game Version Identifier: abcd1234-12345678').kind,'version_identifier')
    def test_unknown(self): self.assertIsNone(parse_line('shield=100%')); self.assertIsNone(parse_line(STAMP+'shield=100%'))

    def test_live_log_paths_blocked(self):
        from sc_copilot.awareness import LogMonitor as DisabledMonitor, discover_logs
        with self.assertRaises(PermissionError):DisabledMonitor(self.path)
        with self.assertRaises(PermissionError):discover_logs()
