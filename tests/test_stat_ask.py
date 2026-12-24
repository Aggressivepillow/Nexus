import json
import tempfile
import unittest
from pathlib import Path

from sc_copilot import stat_ask
from sc_copilot.core import Knowledge

SHIPS = [{'name': 'Gladius', 'version': '4.10.3', 'agility': {'pitch': 68, 'yaw': 52, 'roll': 200}, 'health': 6110,
          'shield_hp': 6336, 'cargo_capacity': 0, 'cross_section': {'length': 10}},
         {'name': 'Gladius', 'version': '5.0.0', 'agility': {'pitch': 70, 'yaw': 52, 'roll': 200},
          'older': {'version': '4.10.3', 'health': 6110}, 'uuid': 'x'},
         {'name': 'C2 Hercules Starlifter', 'version': '4.10.3', 'cargo_capacity': 696},
         {'name': 'M2 Hercules Starlifter', 'version': '4.10.3', 'cargo_capacity': 522}]
SHIELD = {'name': 'FR-76', 'version': '4.10.3', 'grade': 'A', 'uuid': 'abc', 'shield': {'max_health': 10560, 'regen_rate': 2323},
          'durability': {'health': 750}}
CORE = {'version': '4.10.3', 'suit_armor': {'damage_resistance': {'physical': {'multiplier': 0.6}}}}


class StatAskTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.kb = Knowledge(Path(self.folder.name) / 'kb.sqlite')
        rows = [('ships', r) for r in SHIPS] + [('items_Shield', SHIELD),
                ('items_Char_Armor_Torso', {**CORE, 'name': 'Morozov-SH Core'}),
                ('items_Char_Armor_Torso', {**CORE, 'name': 'Morozov-SH Core Thule'})]
        with self.kb.connect() as db:
            db.executemany("INSERT INTO records(category,name,body,source,version) VALUES (?,?,?,'test',?)",
                           [(c, r['name'], json.dumps(r), r['version']) for c, r in rows])

    def say(self, question):
        return stat_ask.reply(self.kb, question)

    def test_one_cell_from_the_newest_record(self):
        self.assertEqual(self.say('What is the pitch rate of the Gladius?'), 'Gladius: pitch 70 deg/s (game version 5.0.0).')
        self.assertIn('yaw 52 deg/s, roll 200 deg/s', self.say('how fast does the Gladius yaw and roll'))
        self.assertIn('figure from 4.10.3', self.say("what's the Gladius hull health"))

    def test_item_rows_and_columns(self):
        self.assertIn('shield strength 10,560 HP', self.say('what are the stats on the FR-76 shield'))
        self.assertIn('physical damage blocked 40%', self.say('how much protection does the Morozov core give'))
        self.assertIn('grade: A', self.say('all stats for the FR-76'))
        self.assertNotIn('abc', self.say('all stats for the FR-76'))

    def test_part_of_a_ship_name_and_several_fits(self):
        self.assertIn('cargo 696 SCU', self.say('how much cargo can the C2 Hercules carry'))
        self.assertTrue(self.say('how much cargo can the Hercules Starlifter carry').startswith('Which one:'))

    def test_other_questions_are_left_alone(self):
        for question in ('what are the stats for tonight', 'how much damage does a fall do', 'how are my shields',
                         'what is the best shield for the Gladius', 'what is the capital of Stanton', '/stats FR-76', 'x' * 500):
            self.assertIsNone(self.say(question), question)


if __name__ == '__main__':
    unittest.main()
