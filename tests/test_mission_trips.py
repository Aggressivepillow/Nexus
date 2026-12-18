import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sc_copilot.manual_awareness import ManualAwareness
from sc_copilot.mission_lifecycle import MissionLedger
from sc_copilot.trip_learning import samples, adapt, open_trips


class TripTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'mission.db'
        self.ledger = MissionLedger(self.path)
        self.owner = SimpleNamespace(mission_ledger=self.ledger, hud_history=SimpleNamespace(ship='Alpha'),
                                     manual_awareness=ManualAwareness())

    def arrive(self, seconds):
        self.ledger.act(self.owner,'prepare',0,'Mining')
        self.ledger.act(self.owner,'depart',1)
        self.ledger.act(self.owner,'arrive',1+seconds)

    def test_persistence_and_median(self):
        for seconds in (60,120,3600):
            self.arrive(seconds)
            self.ledger.active.direct_trip = ('A','B')
            self.ledger.act(self.owner,'complete',seconds+2)
        records = MissionLedger(self.path).records('Alpha')
        self.assertEqual(samples(records,'Beta'), {})
        self.assertEqual(adapt([],{},samples(records[:2],'Alpha'))[0],[])
        groups = samples(records + records,'Alpha')
        edges, sources = adapt([('A','B',5)],{('A','B'):'estimated · stock SCM'},groups)
        self.assertEqual(edges,[('A','B',2)])
        self.assertIn('3 direct trips',sources['A','B'])
        for labels in ({},{('A','B'):'saved fuel route'}):
            self.assertEqual(adapt([('A','B',5)],labels,groups)[0],[('A','B',5)])

    def test_skips_unconfirmed_private_failed_and_abandoned(self):
        for case in ('private','untagged','abandon','failed','zero'):
            self.arrive(0 if case=='zero' else 100)
            if case != 'untagged':
                self.ledger.active.direct_trip = ('A','B')
            if case == 'private':
                self.ledger.privacy_on()
                self.assertIsNone(self.ledger.active.direct_trip)
            if case == 'failed':
                self.ledger.active.result = 'Failed'
            self.ledger.act(self.owner,'abandon' if case=='abandon' else 'complete',110)
        records = self.ledger.records('Alpha')
        self.assertEqual(len(records),4)
        self.assertEqual(samples(records,'Alpha'),{})

    def test_fuel_persistence(self):
        self.arrive(180)
        self.ledger.active.direct_trip = ('A','B')
        self.ledger.active.trip_fuel = {'Quantum': 12, 'Hydrogen': 0}
        self.ledger.act(self.owner,'complete',200)
        row = MissionLedger(self.path).records('Alpha')[0]
        self.assertEqual(row['trip_fuel'], {'Quantum': 12, 'Hydrogen': 0})

    def test_recent_window_and_reverse(self):
        rows = [dict(id=str(i), ship='Alpha', direct_trip=['A','B'], outcome='Record closed',
                     departed='a', arrived='b', duration_seconds=i) for i in range(1,15)]
        rows[-1]['direct_trip'] = ['B','A']
        groups = samples(rows,'Alpha')
        self.assertEqual(groups['A','B'],list(range(1,10)))
        self.assertEqual(groups['B','A'],[14])

    @unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt required')
    def test_dialog(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication, QWidget, QDialog, QDialogButtonBox, QComboBox, QLineEdit
        app = QApplication.instance() or QApplication([])
        parent = QWidget()
        parent.owner = self.owner
        self.arrive(120)
        def tag(dialog):
            a,b = dialog.findChildren(QComboBox)
            next(f for f in dialog.findChildren(QLineEdit) if f.accessibleName() == 'Quantum used').setText('17')
            a.setCurrentText('A')
            b.setCurrentText('B')
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
        with patch.object(QDialog,'exec',tag):
            open_trips(parent)
        self.assertEqual(self.ledger.active.direct_trip,('A','B'))
        self.assertEqual(self.ledger.active.trip_fuel, {'Quantum':17})
        parent.close()
