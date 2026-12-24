import json
import tempfile
import unittest
from pathlib import Path

from sc_copilot import rock_break
from sc_copilot.core import Knowledge
from sc_copilot.tool_fit import Fits,part


def laser(name,power,resistance=None,slots=1):
    return {'name':name,'size':1,'type':'WeaponMining','mining_laser':{'laser_power':{'max':power},'module_slots':slots,'modifier_map':{} if resistance is None else {'resistance':resistance}}}


def gadget(name,resistance):
    return {'name':name,'classification':'Mining.Gadget','mining_modifier':{'modifier_map':{'resistance':resistance}}}


class Parse(unittest.TestCase):
    def test_figures_are_read_in_any_order(self):
        for text in ('can my laser break a 12000 kg rock with 30% resistance?','Can I break this rock, mass 12,000 resistance 30',
                     'nexus, will this crack? resistance is 30 percent and it is 12k mass','could I fracture a 12000 rock at 30 resistance'):
            self.assertEqual(rock_break.parse(text),{'mass':12000,'resistance':30},text)

    def test_missing_figures(self):
        self.assertEqual(rock_break.parse('can my laser break this rock'),{'mass':None,'resistance':None})
        self.assertEqual(rock_break.parse('can I break a rock with zero resistance'),{'mass':None,'resistance':0})

    def test_other_talk_is_left_alone(self):
        for text in ('can i break the law','break down the payout','i can break that rock later','what breaks a rock','can the gladius break orbit'):
            self.assertIsNone(rock_break.parse(text),text)


class Answers(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.kb=Knowledge(Path(self.tmp.name)/'kb.sqlite')
        rows=[('items_WeaponMining',laser('Helix I Mining Laser',3900,-30)),('items_WeaponMining',laser('Helix II Mining Laser',4930,-30)),
              ('items_WeaponMining',laser('Arbor MH1 Mining Laser',2340,25)),
              ('items_Gadget',gadget('Sabir',-50))]
        with self.kb.connect() as db:
            for i,(category,body) in enumerate(rows):
                db.execute('INSERT INTO records(category,name,body) VALUES(?,?,?)',(category,body['name'],json.dumps(body)))
        self.fits=Fits(str(Path(self.tmp.name)/'fits.json'))

    def ask(self,text):return rock_break.reply(self.kb,text,fits=self.fits)

    def test_yes_close_and_no(self):
        # Helix I: 0.3 resistance x 0.7 = 0.21, so 12000 x 0.2 / 0.79 = 3038 of 3900.
        out=self.ask('can a helix 1 break a 12000 kg rock with 30% resistance')
        self.assertTrue(out.startswith('Yes, it should break'),out);self.assertIn('3,038',out);self.assertIn('community estimate',out)
        self.assertTrue(self.ask('can a helix 1 break a 15000 kg rock with 30% resistance').startswith('Probably'))
        out=self.ask('can a helix i break a 25000 kg rock with 30% resistance')
        self.assertTrue(out.startswith('No:'),out);self.assertIn('bring another miner',out)

    def test_the_number_of_the_laser_is_kept(self):
        self.assertIn('Helix II',self.ask('can a helix two break a 9000 kg rock with 10 resistance'))

    def test_a_gadget_that_would_do_it_is_named_and_counted(self):
        out=self.ask('can an arbor mh1 break a 7000 kg rock with 40 resistance')
        self.assertTrue(out.startswith('No:'),out);self.assertIn('Sabir gadget',out)
        self.assertTrue(self.ask('can an arbor mh1 with a sabir break a 7000 kg rock with 40 resistance').startswith('Yes'))

    def test_asks_for_what_is_missing(self):
        self.assertIn('mass',self.ask('can my laser break this rock'))
        self.assertIn('Say which one',self.ask('can my laser break a 9000 kg rock with 10 resistance'))

    def test_passive_module_power_counts(self):
        tool=part('WeaponMining',laser('Helix I Mining Laser',1000))
        module=part('MiningModifier',{'name':'Rieger','mining_modifier':{'type':'Passive','power_modifier':0.15,'modifier_map':{}}})
        self.assertAlmostEqual(rock_break.totals([(tool,[module])])[0],1150)


if __name__=='__main__':unittest.main()
