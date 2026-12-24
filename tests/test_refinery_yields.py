"""Best refinery for an ore, from saved UEX yields (2026-12-24)."""
import tempfile,unittest
from pathlib import Path

from sc_copilot import refinery_yields as ry,service_ask
from sc_copilot.copilot_voice import wake_command
from sc_copilot.core import Knowledge
from sc_copilot.intelligence import route_question


def row(ore,place,system,value):return {'commodity_name':ore,'space_station_name':place,'star_system_name':system,'value':value}


YIELDS=[row('Quantainium (Raw)','ARC-L1','Stanton',-3),row('Quantainium (Raw)','Levski','Nyx',8),row('Quantainium (Raw)','Checkmate','Pyro',2),
        row('Gold (Ore)','MIC-L1','Stanton',5),row('Gold (Ore)','HUR-L2','Stanton',5),row('Gold (Ore)','broken','Stanton','lots')]
METHODS=[{'name':'Dinyx Solventation','rating_yield':3,'rating_cost':1,'rating_speed':1},
         {'name':'XCR Reaction','rating_yield':1,'rating_cost':3,'rating_speed':3}]


def fetcher(part):return YIELDS if part=='refineries_yields' else METHODS


class RefineryTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.kb=Knowledge(Path(folder.name)/'kb.sqlite')

    def ask(self,text):return route_question(self.kb,text,{})

    def test_without_saved_yields_it_says_how_to_get_them(self):
        self.assertIn('/refinery-yields',self.ask('where should I refine quantainium'))

    def test_best_station_first_and_system_narrows(self):
        ry.refresh(self.kb,fetcher=fetcher)
        for words in ('where should I refine Quantanium?',"what's the best refinery for quantainium",'best quantainium refinery','where is the best place to refine quantainium'):
            self.assertIn('Best for Quantainium: Levski (Nyx), +8% yield',self.ask(words),words)
        self.assertIn('ARC-L1',self.ask('where should I refine quantainium in Stanton'))
        self.assertIn('HUR-L2 (Stanton), MIC-L1 (Stanton), +5%',self.ask('where do I refine gold'))
        self.assertIn('no refinery yield for Tin',self.ask('best refinery for tin'))

    def test_methods(self):
        ry.refresh(self.kb,fetcher=fetcher)
        self.assertIn('Dinyx',self.ask("what's the best refining method"))
        self.assertIn('Dinyx',self.ask('which refining method is cheapest'))
        self.assertIn('XCR',self.ask('what is the fastest refinery method'))

    def test_other_questions_are_left_alone(self):
        for words in ('where is the nearest refinery','where can I sell gold','best ore to mine','is my refinery done','where can I mine quantainium'):
            self.assertIsNone(ry.parse(words),words)
        self.assertIsNone(service_ask.parse('where should I refine gold'))
        self.assertIsNotNone(service_ask.parse('where is the nearest refinery'))
        self.assertEqual(wake_command('best refinery for gold'),'shortcut')

    def test_sync_fetches_weekly_and_a_failure_keeps_the_old_copy(self):
        self.assertIn('refreshed',ry.keep_fresh(self.kb,now=1000,fetcher=fetcher))
        self.assertEqual(ry.keep_fresh(self.kb,now=1000+ry.AGE-1,fetcher=self.fail_fetch),'')
        self.assertIn('saved ones are kept',ry.keep_fresh(self.kb,now=1000+ry.AGE+1,fetcher=self.fail_fetch))
        self.assertEqual(ry.saved(self.kb)[0],1000)
        with self.assertRaises(ValueError):ry.trimmed([],METHODS)

    def fail_fetch(self,part):raise OSError('offline')


if __name__=='__main__':unittest.main()
