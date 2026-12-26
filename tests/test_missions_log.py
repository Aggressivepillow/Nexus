"""Open contracts followed from log events, and plans noted from speech. Made-up events."""
import tempfile
import unittest
from pathlib import Path

from sc_copilot import handy,missions_log as ml
from sc_copilot.game_log import Event


class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.data=Path(tmp.name);self.file=ml.path(self.data)

    def names(self):return [r['name'] for r in ml.load(self.file)]

    def test_accept_and_finish(self):
        ml.follow([Event('contract-accepted','Haul Ore',mission='a'),Event('contract-accepted','Bounty',mission='b')],self.file)
        self.assertEqual(self.names(),['Haul Ore','Bounty'])
        ml.follow([Event('contract-complete','Haul Ore')],self.file);ml.follow([Event('mission-ended',mission='b')],self.file)
        self.assertEqual(self.names(),[])

    def test_plans_go_on_the_list(self):
        for said,item in (('Later I need to sell my ore','sell my ore'),("I'm going to refuel at Everus after this",'refuel at Everus')):
            self.assertEqual(handy.parse(said),('plan',item))
        for said in ('what should I do later?','I need to know where I am','lower the landing gear'):
            self.assertNotEqual((handy.parse(said) or ('',))[0],'plan')
        self.assertIn('Noted',handy.apply(self.data,'plan','sell my ore'))
        ml.follow([Event('contract-accepted','Haul Ore',mission='a')],self.file)
        self.assertEqual(handy.parse("what's on my plate?"),('work',''))
        reply=handy.apply(self.data,'work')
        self.assertIn('Haul Ore',reply);self.assertIn('sell my ore',reply)
        self.assertIn('Private',handy.apply(self.data,'plan','x y z',private=True))


if __name__=='__main__':unittest.main()
