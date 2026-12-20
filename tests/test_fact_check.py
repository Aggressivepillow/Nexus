import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.fact_check import unverified,note,cargo_answer

def kb_with_ships(folder):
    kb=Knowledge(Path(folder)/'db.sqlite')
    with kb.connect() as db:
        for name,cargo in (('Railen',640),('Gladius',None),('C2 Hercules',696)):
            body={'name':name,'description':'ship'}
            if cargo is not None:body['cargo_capacity']=cargo
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',name,json.dumps(body),'fixture','4.0.1'))
    return kb

class FactCheckTests(unittest.TestCase):
    def test_unverified_numbers(self):
        reply='The Railen holds 640 SCU, pays 200 XP per contract, and an ATLS costs 75,600 aUEC. You need 5k rep.'
        self.assertEqual(unverified(reply,'cargo_capacity: 640','price 75600'),['200 XP','5k rep'])
        self.assertEqual(unverified(reply,'640 200 75,600 5000'),[])
        self.assertEqual(unverified('Speed 200 m/s',''),[])        # only cargo, money, XP and rep units
        self.assertEqual(unverified('1 SCU box',''),[])
        self.assertEqual(unverified(None),[])
        self.assertEqual(note(['200 XP']),'Unverified: 200 XP is not in the records I was given; check in game.')
        self.assertEqual(note([]),'')

    def test_cargo_answer_from_records(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=kb_with_ships(folder)
            self.assertEqual(cargo_answer(kb,'How much cargo does the Railen hold?'),'The Railen holds 640 SCU in my records.')
            self.assertEqual(cargo_answer(kb,'how much cargo can my ship carry','railen'),'The Railen holds 640 SCU in my records.')
            self.assertIn('Which ship',cargo_answer(kb,'how much cargo can it hold'))
            self.assertIn("don't list a cargo capacity",cargo_answer(kb,'what is the cargo capacity of the Gladius'))
            self.assertIn("won't guess",cargo_answer(kb,'how much cargo does the Melvet hold'))
            self.assertIsNone(cargo_answer(kb,'how fast is the Railen'))

if __name__=='__main__':unittest.main()


class AnswerGroundingTests(unittest.TestCase):
    def test_answer_flags_numbers_and_carries_notes_and_callsign(self):
        from sc_copilot.core import answer
        from sc_copilot.intelligence import preferences
        seen=[]
        class Provider:
            def chat(self,messages):
                seen.append(messages);return 'The Railen holds 640 SCU and each contract pays 200 XP.'
        with tempfile.TemporaryDirectory() as folder:
            kb=kb_with_ships(folder)
            preferences(kb,'callsign','Vega')
            with self.assertRaises(ValueError):preferences(kb,'callsign','<script>')
            result=answer('Tell me about hauling with the Railen ship cargo',kb,Provider(),session_notes='Player said this session (unverified): goal: rank up.')
            system=seen[0][0]['content']
            self.assertIn('never address or mention an audience',system);self.assertIn('Vega',system)
            self.assertIn('session goal is stated',system)
            self.assertTrue(any('rank up' in m['content'] for m in seen[0][1:]))
            self.assertIn('Unverified: 200 XP',result);self.assertNotIn('640 SCU is',result)
            preferences(kb,'private','on');seen.clear()
            answer('Tell me about hauling with the Railen ship cargo',kb,Provider(),session_notes='Player said this session (unverified): goal: rank up.')
            self.assertFalse(any('rank up' in m['content'] for m in seen[0]))
