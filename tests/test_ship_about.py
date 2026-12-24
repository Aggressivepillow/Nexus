import json
import tempfile
import unittest
from pathlib import Path

from sc_copilot.core import Knowledge
from sc_copilot.intelligence import route_question
from sc_copilot.ship_about import parse, reply

SHIPS = (
    {'name': 'Gladius', 'version': '4.10.3-LIVE', 'role': 'Light Fighter', 'career': 'Combat', 'crew': {'min': 1, 'max': 1},
     'sizes': {'length': 21, 'beam': 17.5, 'height': 5.5}, 'seating': {'beds': 0, 'medical_beds': None, 'crew_stations': 1},
     'weaponry': {'fixed_weapons': {'weapons': [{'name': 'Panther'}, {'name': 'Panther'}]}, 'missiles': {'count': 6}},
     'ports': [{'type': 'Shield', 'equipped_item': {'name': 'AllStop'}}, {'type': 'QuantumDrive', 'equipped_item': {'name': 'Beacon'}}]},
    {'name': 'Cutlass Red', 'version': '4.10.3-LIVE', 'crew': {'min': 2, 'max': 2},
     'seating': {'beds': 4, 'medical_beds': {'T3': 2}}},
    {'name': 'Constellation Mk IV Andromeda', 'version': '4.10.3-LIVE', 'crew': {'min': 4, 'max': 5}},
    {'name': 'Constellation Mk IV Taurus', 'version': '4.10.3-LIVE', 'crew': {'min': 3, 'max': 4}},
    {'name': '890 Jump', 'version': '4.10.3-LIVE', 'sizes': {'length': 210}},
)


class ShipQuestions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.kb = Knowledge(Path(cls.folder.name) / 'k.sqlite')
        with cls.kb.connect() as db:
            for ship in SHIPS:
                db.execute('INSERT INTO records(category,name,body,source,version) VALUES(?,?,?,?,?)',
                           ('ships', ship['name'], json.dumps(ship), 'test', ship['version']))

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def said(self, question):
        return reply(self.kb, question) or ''

    def test_crew_and_solo(self):
        self.assertIn('crew of 1', self.said('how many people can crew the gladius'))
        self.assertIn('4 to 5 crew', self.said('how many crew does the constellation andromeda need'))
        self.assertIn('not meant to be run alone', self.said('can i fly the cutlass red alone'))
        self.assertIn('Which one: Constellation', self.said('how many people can crew the constellation'))

    def test_size_guns_parts_and_role(self):
        self.assertIn('21 m long', self.said('what size is the gladius'))
        self.assertIn('2x Panther; 6 missiles', self.said('what guns does the gladius come with'))
        self.assertIn('quantum drive: Beacon', self.said('what quantum drive does the gladius use'))
        self.assertIn('Light Fighter', self.said('what is the gladius for'))

    def test_beds(self):
        self.assertIn('2 tier 3 medical beds', self.said('does the cutlass red have a med bed'))
        self.assertIn('no bed', self.said('is there a bed in the gladius'))

    def test_left_alone_when_no_ship_is_named(self):
        for question in ('what is the mobiglas for', 'how big is my ship', 'how long is a jump', '/size gladius'):
            with self.subTest(question=question):
                self.assertIsNone(reply(self.kb, question))
        self.assertIsNone(parse('how much does the gladius cost'))

    def test_the_advisor_routes_it(self):
        self.assertIn('21 m long', route_question(self.kb, 'how big is the gladius', {}))


if __name__ == '__main__':
    unittest.main()
