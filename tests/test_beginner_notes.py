import unittest

from sc_copilot.field_notes import NOTES, picks, said
from sc_copilot.item_value import parse


def titles(question):
    return [row[1] for row in picks(question)]


class BeginnerNotes(unittest.TestCase):
    ASKED = {
        'what should i do first': 'Your first session',
        'i just started what do i do': 'Your first session',
        'how do i accept a mission': 'Accepting contracts',
        'how do i get out of my seat': 'Getting out of a seat or bed',
        'how do i store my ship': 'Storing your ship',
        'how do i loot a body': 'Inventory and looting',
        'what happens to my gear when i die': 'Losing gear when you die',
        'how do i eat food': 'Food and drink',
        "why can't i shoot in the city": 'Armistice zones',
        'how do i holster my gun': 'Weapons in your hands',
        'how do i switch weapons': 'Weapons in your hands',
        'how do i lock a missile': 'Targeting and missiles',
        'how do i use the freight elevator': 'Freight elevator and loading cargo',
        'how do i open the cargo ramp': 'Doors and ramps',
        'how do i rent a ship': 'Buying and renting ships',
        'why do i black out': 'Blackouts and G-force',
        'how do i exit my ship in space': 'Floating in space (EVA)',
        'how do i get to hurston': 'Setting a route',
        'where can i sell my gems': 'Selling what you mine',
    }

    def test_each_question_reaches_its_note_first(self):
        for question, title in self.ASKED.items():
            with self.subTest(question=question):
                self.assertEqual(titles(question)[:1], [title])

    def test_other_questions_get_none_of_the_new_notes(self):
        for question in ('how much does the gladius cost', 'what is the best mining ship', 'how do i pay a fine'):
            with self.subTest(question=question):
                self.assertFalse(set(titles(question)) & set(self.ASKED.values()))

    def test_flight_keys_are_the_current_defaults(self):
        keys = next(n[2] for n in NOTES if n[0] == 'Basic keys')
        self.assertIn('Right Alt and R', keys)
        self.assertIn('Left Alt and C is cruise control', keys)

    def test_newer_notes_say_which_guides_they_cover(self):
        self.assertIn('5.0', picks('how do i eat food')[0][4])
        self.assertIn('4.10', picks('how do i refine ore')[0][4])

    def test_a_kind_of_thing_is_not_looked_up_as_an_item(self):
        self.assertIsNone(parse('how do i buy a ship'))
        self.assertIsNone(parse('where can i sell my gems'))
        self.assertEqual(parse('how much does the gladius cost')[1], 'gladius')

    def test_plain_bed_questions_are_answered_without_the_model(self):
        for question, reach in (('what is a T1 med bed', '750 million km'), ('What does a tier 3 med bed do?', '50 km'), ("what's a tier 2 medical bed", '8,000 km')):
            with self.subTest(question=question):
                self.assertIn(reach, said(question))
                self.assertIn('does not move your regeneration point', said(question))
        self.assertIn('come back in that bed', said('how do I log out safely'))
        self.assertIn('come back in that bed', said('what does bed logging do'))
        self.assertIn('set it yourself', said('how do I set my respawn point'))

    def test_longer_bed_questions_still_reach_their_own_advisor(self):
        for question in ('where is the nearest med bed', 'how do I revive someone with a med bed', 'does the cutlass red have a med bed',
                         'how do I log out of the mobiGlas app', 'what is a medpen'):
            with self.subTest(question=question):
                self.assertIsNone(said(question))


if __name__ == '__main__':
    unittest.main()
