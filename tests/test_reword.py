import unittest

import sweep_first_list as first
import sweep_second_list as second
from sc_copilot import heard_names, reword, voice_sweep
from sc_copilot.misheard import repaired

KNOWN = {'place': {}, 'ship': {}, 'good': {}}


class RewordTests(unittest.TestCase):
    def test_other_words_for_a_known_question(self):
        for said, meant in (('How much for a MOLE?', 'How much is a MOLE?'), ('Nexus, which ship costs the least?', 'Nexus, what is the cheapest ship?'),
                            ('set a 3 minute timer', 'set a timer for 3 minutes')):
            self.assertEqual(reword.reworded(said), meant)
            self.assertEqual(repaired(said, KNOWN), meant)

    def test_ordinary_talk_and_orders_are_left_alone(self):
        for text in ('lock every door', 'open the doors', 'how much for that', 'what is your name for this ship', 'where do i get to Pyro'):
            self.assertEqual(reword.reworded(text), text)

    def test_listed_mishearings_are_listed_once_per_kind(self):
        for names in (heard_names.PLACE, heard_names.SHIP, heard_names.BUY, heard_names.GUN, heard_names.GOOD):
            said = [s for all_said in names.values() for s in all_said.split('|')]
            self.assertEqual(len(said), len(set(said)))

    def test_the_overnight_mishearings_are_put_right(self):
        for heard, meant in (('How many SEU does the golem hold?', 'How many SCU does the golem hold?'),
                             ('What is the whole health of the mule?', 'What is the hull health of the mule?'),
                             ('What oars are on terminus?', 'What ores are on terminus?'),
                             ('What is the L21 Wolf Good 4?', 'What is the L21 Wolf good for?'), ('How much does titanium cell for?', 'How much does titanium sell for?'),
                             ('Divers power to weapons.', 'divert power to weapons.'), ('Deploy Chef', 'deploy chaff')):
            with self.subTest(heard=heard):
                self.assertEqual(repaired(heard, KNOWN).casefold(), (meant or heard).casefold())
        for text in ('he checked now', 'the chef will deploy', 'we should sell for less'):
            self.assertEqual(repaired(text, KNOWN), text)

    def test_the_hull_ships_are_not_the_players_hull(self):
        from sc_copilot.copilot_voice import topic
        self.assertIsNone(topic('tell me the stats on the Hull A'))
        self.assertIsNone(topic('give me all the stats for the Hull C'))
        self.assertEqual(topic('how is my hull'), 'hull')

    def test_a_timer_can_be_said_length_first(self):
        from sc_copilot.timed_reminders import parse
        self.assertEqual(parse('Set a three minute timer.')[:2], ('add', 180))

    def test_the_sets_of_sentences_share_little(self):
        old = {l for text in (first.LIST, second.LIST) for l in text.splitlines() if '|' not in l}
        new = {c[2] for c in voice_sweep.cases()}
        self.assertLess(len(old & new), 30)          # short orders have only so many wordings


if __name__ == '__main__':
    unittest.main()
