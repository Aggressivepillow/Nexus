import unittest

import sweep_first_list as first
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

    def test_the_two_sets_of_sentences_share_little(self):
        old = {l for l in first.LIST.splitlines() if '|' not in l}
        new = {c[2] for c in voice_sweep.cases()}
        self.assertLess(len(old & new), 10)


if __name__ == '__main__':
    unittest.main()
