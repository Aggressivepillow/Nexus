import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.advanced import journal_event

class AdvancedTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);root=Path(d.name);self.kb=Knowledge(root/'db');self.snap=root/'kb.json'
        self.data={'ships':[{'name':'Test','version':'v','power':{'generation_segments':10},'ports':[{'name':'port','editable':True,'sizes':{'min':1,'max':1},'compatible_types':[{'type':'PowerPlant'}],'port_tags':[],'equipped_item_uuid':'old'}]}],'items_PowerPlant':[{'name':'Stock','uuid':'old','type':'PowerPlant','size':1,'version':'v','required_tags':[],'power_plant':{'power_segment_generation':10}},{'name':'New','type':'PowerPlant','size':1,'version':'v','required_tags':[],'power_plant':{'power_segment_generation':15}},{'name':'Too big','type':'PowerPlant','size':2,'version':'v','required_tags':[]}],'locations':[{'name':'Here'}]};self.import_data()
    def import_data(self):self.snap.write_text(json.dumps(self.data));self.kb.ingest(self.snap)
    def cmd(self,q):return command(self.kb,q)
    def test_build(self):
        self.assertIn('Saved',self.cmd('/build-create My build | Test'))
        self.assertIn('Saved',self.cmd('/build-set My build | port | PowerPlant | New'))
        self.assertIn('estimated generation 15',self.cmd('/build-show My build'))
        self.assertIn('Rejected',self.cmd('/build-set My build | port | PowerPlant | Too big'))
        self.assertIn('New',self.cmd('/build-show My build'))
        self.cmd('/build-remove My build | port');self.assertIn('estimated generation 10',self.cmd('/build-show My build'))
        self.cmd('/build-delete My build');self.assertIn('No saved',self.cmd('/builds'))
    def test_patch_change(self):
        self.cmd('/build-create Mine | Test');self.data['ships'][0]['version']='v2';self.import_data();self.assertIn('snapshot changed',self.cmd('/build-show Mine'))
    def test_combat(self):
        self.assertIn('total 75.00s',self.cmd('/combat-model 1000 | 2000 | 100 | 50 | 10 | 20'))
        self.assertIn('does not deplete',self.cmd('/combat-model 1000 | 2000 | 100 | 10 | 10 | 20'))
        self.assertIn('Advisor input',self.cmd('/combat-model 1000 | 2000 | nan | 50 | 10 | 20'))
    def test_profit(self):
        self.assertIn('1,560.00 UEC/h',self.cmd('/profit salvage | 10 | 100 | 10 | 20 | 30 | 90'))
        self.assertIn('Advisor input',self.cmd('/profit salvage | 10 | 100 | 10 | 20 | 0 | 90'))
    def test_journal(self):
        self.cmd('/journal-add hello');journal_event(self.kb,'disconnect','code unknown');self.assertIn('hello',self.cmd('/journal'));self.assertIn('disconnect',self.cmd('/journal'));self.cmd('/journal-clear');self.assertIn('empty',self.cmd('/journal'))
    def test_crew_rumor(self):
        self.assertIn('coordination checklist',self.cmd('/crew-guide engineer'));self.assertIn('not a confirmed discovery',self.cmd('/rumor Here'))
