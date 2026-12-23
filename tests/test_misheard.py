"""Names that speech recognition got wrong (sc_copilot/misheard.py)."""
import unittest

from test_answer_check import Base
from sc_copilot import misheard as m
from sc_copilot.answer_check import CASES, SAYINGS

KNOWN = {'place': {m.letters(n): n for n in ('Crusader', 'Lorville', 'Hurston', 'Daymar', 'microTech', 'Area18', 'Port Tressler', 'ArcCorp', 'Pyro', 'Stanton')},
         'ship': {m.letters(n): n for n in ('Gladius', 'Buccaneer', 'Cutlass', 'Cutlass Black', 'Carrack', 'Caterpillar', 'cat', 'Constellation', 'Constellation Taurus', 'Sabre', 'Arrow', 'Aurora MR')},
         'good': {m.letters(n): n for n in ('Laranite', 'Gold')}}


class RepairTests(unittest.TestCase):
    def test_misheard_names_are_put_right(self):
        for said, want in (('where can I refuel near crew sader', 'where can I refuel near Crusader'), ('where can I refuel near Laura ville?', 'where can I refuel near Lorville?'),
                           ('where can I repair my ship near hers ton', 'where can I repair my ship near Hurston'), ('where can I refuel near day mar', 'where can I refuel near Daymar'),
                           ('how do I fight a glad he is', 'how do I fight a Gladius'), ('how do I escape a buck and ear', 'how do I escape a Buccaneer'), ('how much is a cut lass black', 'how much is a Cutlass Black'),
                           ('where can I buy a carrick', 'where can I buy a Carrack'), ('how long is the claim on a cat a pillar', 'how long is the claim on a Caterpillar'),
                           ('how much is a constellation tourist', 'how much is a Constellation Taurus'), ('where can I sell lara knight', 'where can I sell Laranite'),
                           ('best trade run with 96 skew', 'best trade run with 96 scu'), ('how is my whole', 'how is my hull'), ('what bounty contracts are there in pie row', 'what bounty contracts are there in Pyro')):
            with self.subTest(said=said): self.assertEqual(m.repaired(said, KNOWN), want)

    def test_right_names_and_ordinary_words_stay(self):
        for said in ('where can I refuel near Crusader', 'where can I buy armor?', 'how much is a pizza', 'how do I fight a cold', 'can I land at night', 'where can I sell my stuff', 'compare the Gladius and the Arrow',
                     'the whole crew is here', '/ship cut lass', '', 'x' * 500, 'how do I fight a fire in the kitchen', 'lower the landing gear', 'I sold 96 SCU of gold for 5000 AUEC', 'any crimestat'):
            with self.subTest(said=said): self.assertEqual(m.repaired(said, KNOWN), said)
        self.assertIsNone(m.repaired(None, KNOWN))


class RecordTests(Base):
    def test_no_common_question_is_changed(self):
        known = m.names(self.kb); self.assertIn('lorville', known['place']); self.assertIn('gladius', known['ship']); self.assertIn('laranite', known['good'])
        for said in [a for c in CASES for a in c.asks] + [s.text for s in SAYINGS]:
            with self.subTest(said=said): self.assertEqual(m.repaired(said, known), said)


if __name__ == '__main__': unittest.main()
