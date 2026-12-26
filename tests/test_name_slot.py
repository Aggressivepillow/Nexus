import unittest

from sc_copilot.misheard import repaired, sound
from sc_copilot.name_slot import best, key, repaired as slot

KNOWN = {'place': {}, 'ship': {}, 'good': {}, 'words': {'morozov', 'helmet', 'medpen'},
         'all place': {key(n): n for n in ("Kant's Peak", 'Farro Data Center V', 'Farro Data Center VIII', 'Gray Gardens Depot', 'Lamina PAF-II', 'Nyx', 'Nyx I')},
         'all ship': {key(n): n for n in ('Sabre', 'Talon', 'C2 Hercules Starlifter', 'Hercules', 'Guardian', 'Guardian QI', 'MOTH', 'HoverQuad', '300i')},
         'all gun': {key(n): n for n in ('Gallant Rifle', 'Myondo Knife', 'S-38 Pistol')},
         'all good': {key(n): n for n in ('Laranite', 'Beryl', 'Iron')}}


class NameSlotTests(unittest.TestCase):
    def fix(self, text):
        return slot(text, KNOWN, sound)

    def test_names_heard_wrong_on_the_owners_pc(self):
        for heard, meant in (("Where can I refuel near can't speak?", "Where can I refuel near Kant's Peak?"),
                             ('Where can I refuel near Faro data center 8?', 'Where can I refuel near Farro Data Center VIII?'),
                             ('What shield does the saber come with?', 'What shield does the Sabre come with?'),
                             ('How much is a Mayan do knife?', 'How much is a Myondo Knife?'),
                             ('What is Laurentite worth?', 'What is Laranite worth?')):
            self.assertEqual(self.fix(heard), meant, heard)
        self.assertEqual(repaired('What is Ironworth?', KNOWN), 'What is Iron worth?')

    def test_the_same_letters_spaced_another_way_are_that_name(self):
        for heard, meant in (('What is the crew size of the hover quad?', 'What is the crew size of the HoverQuad?'),
                             ('How many guns does the 300 I have?', 'How many guns does the 300i have?'),
                             ('Where can I buy a S38 pistol?', 'Where can I buy a S-38 Pistol?'),
                             ('Where can I refuel near Lamina PAF2?', 'Where can I refuel near Lamina PAF-II?')):
            self.assertEqual(self.fix(heard), meant, heard)
        self.assertEqual(repaired('Where can I refuel near-kinder plots?', KNOWN), 'Where can I refuel near kinder plots?')

    def test_pitch_rate_and_trailing_slashes(self):
        for heard in ('Hitch rate of the Perseus.', 'Hit rate of the Perseus.'):
            self.assertEqual(repaired(heard, KNOWN), 'pitch rate of the Perseus.')
        self.assertEqual(repaired('Is my gear up? //', KNOWN), 'Is my gear up?')

    def test_a_numeral_heard_as_part_of_the_name(self):
        self.assertEqual(self.fix('Is it night at NYXI?'), 'Is it night at Nyx I?')

    def test_a_listed_mishearing_is_used_only_where_that_kind_of_name_goes(self):
        self.assertEqual(self.fix('How fast is the talent?'), 'How fast is the Talon?')
        self.assertEqual(self.fix('What is talent worth?'), 'What is talent worth?')

    def test_what_was_meant_as_said_is_left_alone(self):
        for text in ('how much cargo does a C2 Hercules hold', 'who makes the guardian blue', 'how much is a Morozov helmet',
                     'where can I sell my cargo', 'what is your advice worth', 'where can I buy a medpen', 'who makes the best ships',
                     'put the gear down', 'is it night at home'):
            self.assertEqual(self.fix(text), text)

    def test_the_number_must_fit(self):
        self.assertEqual(best('Farro Data Center 5', KNOWN['all place'], sound), 'Farro Data Center V')


if __name__ == '__main__':
    unittest.main()
