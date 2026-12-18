import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sc_copilot.core import Knowledge
from sc_copilot.mission_specs import lookup, Stock
from sc_copilot.mission_recommendations import Preferences, PreferenceStore


class StockTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.kb = Knowledge(self.path / 'knowledge.sqlite')

    def add(self, name, **fields):
        body = json.dumps(dict(name=name, version='fixture', **fields))
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)', ('ships', name, body, 'fixture', 'fixture'))

    def test_local_specs(self):
        self.add('MISC Test', cargo_capacity=16, role='Exploration', ore_capacity=2,
                 quantum={'quantum_fuel_capacity': 500}, speed={'scm': 120})
        stock = lookup(self.kb, 'Test')
        self.assertEqual(stock.cargo, 16)
        self.assertEqual(set(stock.suggestions), {'Hauling', 'Mining', 'Exploration'})
        for value in ('fixture', 'MISC Test', '500', '120 m/s'):
            self.assertIn(value, stock.summary)
        self.assertEqual(lookup(self.kb, 'Te'), Stock())
        self.add('RSI Test')
        self.assertEqual(lookup(self.kb, 'Test'), Stock())
        self.add('MISC Test')
        self.assertEqual(lookup(self.kb, 'MISC Test'), Stock())

    def test_missing_and_invalid(self):
        self.assertEqual(lookup(None, 'Test'), Stock())
        self.add('Arrow', cargo_capacity=True, ore_capacity=-1, role='Light Fighter')
        stock = lookup(self.kb, 'Arrow')
        self.assertIsNone(stock.cargo)
        self.assertEqual(stock.suggestions, ('Combat',))

    def test_explicit_empty_beats_suggestions(self):
        default = Preferences(('Mining',))
        for store in (PreferenceStore(), PreferenceStore(self.path / 'prefs.sqlite')):
            self.assertEqual(store.load('Test', default), default)
            self.assertEqual(store.load('Test'), Preferences())
            store.save('Test', Preferences())
            self.assertEqual(store.load('Test', default), Preferences())
