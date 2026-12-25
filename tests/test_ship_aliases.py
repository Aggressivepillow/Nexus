import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import named,command
from sc_copilot.intelligence import ship_names
from sc_copilot.item_value import reply
from sc_copilot.ship_aliases import family
from sc_copilot.stat_ask import ship

class ShipAliasTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.kb=Knowledge(Path(temp.name)/'kb.sqlite')
        for title in ('MISC Prospector','MISC Prospector Alliance','MISC Prospector Wikelo Work Special','Anvil Arrow','AEGIS Gladius','MOLE'):
            self.add(title)
    def add(self,title,version='fixture'):
        with self.kb.connect() as db:
            db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',title,json.dumps({'name':title,'version':version}),'fixture',version))
    def test_shorthand_preserves_variants(self):
        self.assertEqual(named(self.kb,'ships','Prospector')['name'],'MISC Prospector')
        self.assertEqual(named(self.kb,'ships','Prospector Alliance')['name'],'MISC Prospector Alliance')
        self.assertEqual(named(self.kb,'ships','Prospector Wikelo Work Special')['name'],'MISC Prospector Wikelo Work Special')
        self.assertIn('MISC Prospector —',command(self.kb,'/ship Prospector'))
        self.assertIn('Anvil Arrow',command(self.kb,'/compare Gladius | Arrow'))
        self.assertEqual(ship_names(self.kb,'Compare Prospector Alliance vs Arrow',{}),['MISC Prospector Alliance','Anvil Arrow'])
        with self.assertRaises(ValueError):named(self.kb,'ships','Prospect')
    def test_ambiguity_and_duplicate_versions_never_guess(self):
        self.add('RSI Prospector')
        with self.assertRaisesRegex(ValueError,'Ambiguous ship name'):named(self.kb,'ships','Prospector')
        self.assertEqual(ship_names(self.kb,'Prospector stats',{}),[])
        self.assertEqual(named(self.kb,'ships','MISC Prospector')['name'],'MISC Prospector')
        self.add('MISC Prospector','old')
        with self.assertRaises(ValueError):named(self.kb,'ships','MISC Prospector')
    def test_marks_are_left_out_and_a_family_is_asked_about(self):
        for title in ('Constellation Mk IV Taurus','Constellation Mk IV Taurus Wikelo War Special','Aurora Mk I CL','Aurora Mk II','Zeus Mk I ES','Zeus Mk II ES'):self.add(title)
        self.assertEqual(named(self.kb,'ships','Constellation Taurus')['name'],'Constellation Mk IV Taurus')
        with self.kb.connect() as db:
            self.assertEqual(ship(db,'Aurora'),['Aurora Mk I CL','Aurora Mk II'])
            self.assertEqual(ship(db,'Zeus ES'),['Zeus Mk I ES','Zeus Mk II ES'])
            self.assertEqual(ship(db,'Aurora Mk II')['name'],'Aurora Mk II')
        self.assertEqual(family(['Cutlass Black','Cutlass Red','Cutlass Black PYAM Exec'],'cutlass'),['Cutlass Black','Cutlass Red'])
        self.assertEqual(family(['Cutlass Black'],'cutlass'),[])
        self.assertEqual(reply(self.kb,'how much is an Aurora'),'Which one: Aurora Mk I CL, Aurora Mk II?')
    def test_exact_name_precedes_alias(self):
        self.add('Prospector')
        self.assertEqual(named(self.kb,'ships','Prospector')['name'],'Prospector')
