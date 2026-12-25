import unittest

from sc_copilot.misheard import repaired, sound
from sc_copilot.name_slot import best, key, repaired as slot

KNOWN = {'place': {}, 'ship': {}, 'good': {}, 'words': {'morozov', 'helmet', 'medpen'},
         'all place': {key(n): n for n in ("Kant's Peak", 'Farro Data Center V', 'Farro Data Center VIII', 'Gray Gardens Depot')},
         'all ship': {key(n): n for n in ('Sabre', 'Talon', 'C2 Hercules Starlifter', 'Hercules', 'Guardian', 'Guardian QI', 'MOTH')},
         'all gun': {key(n): n for n in ('Gallant Rifle', 'Myondo Knife')},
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

    def test_what_was_meant_as_said_is_left_alone(self):
        for text in ('how much cargo does a C2 Hercules hold', 'who makes the guardian she', 'how much is a Morozov helmet',
                     'where can I sell my cargo', 'what is your advice worth', 'where can I buy a medpen', 'who makes the best ships',
                     'put the gear down', 'is it night at home'):
            self.assertEqual(self.fix(text), text)

    def test_the_number_must_fit(self):
        self.assertEqual(best('Farro Data Center 5', KNOWN['all place'], sound), 'Farro Data Center V')


if __name__ == '__main__':
    unittest.main()
