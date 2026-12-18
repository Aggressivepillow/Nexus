import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sc_copilot.core import Knowledge
from sc_copilot.mission_gear import analyze, review


class GearScanTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.kb = Knowledge(Path(folder.name) / 'catalog.sqlite')
        self.roles = ('Mining', 'Combat', 'Hauling', 'Exploration', 'Everyday flight')

    def add(self, category, name, **values):
        body = json.dumps(dict(name=name, version='v1', **values))
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)', (category, name, body, 'fixture', 'v1'))

    def test_exact_catalog_names_and_ambiguity(self):
        self.add('items_WeaponMining', 'Fixture Alpha')
        self.add('items_WeaponGun', 'Fixture Beta')
        self.add('items_QuantumDrive', 'Fixture Gamma')
        row = ('stamp', '2 × Fixture BETA', 'fixture gamma', '1x Fixture  Alpha')
        self.assertEqual(analyze(self.kb, self.roles, row, {}), {})
        self.add('items_WeaponGun', 'Fixture Alpha')
        self.assertEqual(set(analyze(self.kb, self.roles, row, {})), {'Mining'})

    def test_partial_records_and_manual_priority(self):
        self.assertEqual(analyze(None, self.roles, None, {}), {})
        self.assertEqual(analyze(None, self.roles, ('stamp','','',''), {}), {})
        row = ('stamp', '2 x ship guns', 'Quantum Drive', 'No mining laser')
        self.assertEqual(set(analyze(None, self.roles, row, {})), {'Mining'})
        row = ('stamp', 'Missile rack', 'QT Drive', 'Mining head')
        self.assertEqual(analyze(None, self.roles, row, {}), {})
        report = ' '.join(review(None, 'Test', self.roles, row, {'Mining':'Cooler'}))
        self.assertIn('Mining excluded', report)
        self.assertIn('Cooler', report)

    def test_suggest_without_excluding(self):
        port = dict(name='Arm', editable=True, sizes=dict(min=1,max=2),
                    compatible_types=[dict(type='WeaponMining')])
        self.add('ships', 'Test', ports=[port])
        self.add('items_WeaponMining', 'Demo Head', type='WeaponMining', size=1, required_tags=[])
        report = ' '.join(review(self.kb, 'Test', ['Mining'], ('stamp','','Cooler',''), {}))
        self.assertIn('check Mining laser', report)
        self.assertIn('Demo Head on Arm', report)
        self.assertNotIn('excluded', report)
