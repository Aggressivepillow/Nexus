import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.telemetry_history import History,exists


class TelemetryHistoryTests(unittest.TestCase):
    def test_history_is_opt_in_and_bounded(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'test.sqlite');h=History(kb)
            self.assertIn('opt-in',h.review())
            with kb.connect() as db:self.assertFalse(exists(db))
            with patch('sc_copilot.telemetry_history.LIMIT',3):
                h.record('a'*64,{'ship_class':'Example','shield_pct':10},received=1)
                h.record('a'*64,{'ship_class':'Example','shield_pct':20},received=2)
                h.record('a'*64,{'ship_class':'Example','shield_pct':30},received=3)
                h.record('b'*64,{'ship_class':'Example','hull_pct':90},received=4)
                result=h.review()
                self.assertIn('3 retained observations, 2 descriptor/ship groups',result)
                self.assertIn('min 20, max 30, present 2/2',result)
                self.assertIn('Hull %: min 90, max 90, present 1/1',result)
                self.assertIn('Cleared 3',h.clear())
                self.assertIn('No recorded',h.review())

    def test_validation_rejects_unrecognized_or_invalid_fields(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'test.sqlite');h=History(kb)
            for values in ({},{'player':'Alice'},{'shield_pct':True},{'hull_pct':float('nan')},{'ship_class':'build ID: 123456'}):
                with self.assertRaises(ValueError):h.record('a'*64,values)
            with self.assertRaises(ValueError):h.record('wrong',{'hull_pct':1})
            with kb.connect() as db:self.assertFalse(exists(db))
