"""Base building status and the material planner."""
import json,tempfile,time,unittest
from pathlib import Path
from sc_copilot import base_plan as bp
from sc_copilot.community_cache import tables as market_tables
from sc_copilot.copilot_voice import route
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command as slash

BLUEPRINT={'uuid':'b1','name':'Test Cooler','requested_version':'4.10.3','ingredients':[{'name':'Agricium','quantity_scu':0.36,'quantity':None},{'name':'Hadanite','quantity_scu':None,'quantity':7}]}


class BaseTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'kb.json';path.write_text(json.dumps({'blueprints_index':[BLUEPRINT,{'uuid':'b2','name':'Bad Item','ingredients':[{'name':'Iron'}]}]}));self.kb=Knowledge(Path(tmp.name)/'kb.sqlite3');self.kb.ingest(path)

    def test_status_is_honest(self):
        for text in ('can I build a base yet?','when is base building coming','how do land claims work','is player base building in the game'):self.assertEqual(bp.parse(text),('status',None),text);self.assertEqual(route(text)[0],'base',text)
        for text in ('build my loadout','what is the base price of a Gladius','how do I build a shield','/bases','',None):self.assertIsNone(bp.parse(text),text)
        text=bp.reply(self.kb,('status',None));self.assertIn("isn't in the game yet",text);self.assertIn('No build costs have been published',text);self.assertIn("isn't in the game yet",bp.reply(self.kb,('status',None),spoken=True))

    def test_project(self):
        self.assertIn('No materials yet',slash(self.kb,'/base-add My outpost | Hurston'));slash(self.kb,'/base-need my outpost | Steel | 200');slash(self.kb,'/base-need My outpost | Quartz | 10')
        with self.kb.connect() as db:
            market_tables(db);db.execute('INSERT INTO market_cache(commodity,fetched,body) VALUES (?,?,?)',('Steel',time.time(),json.dumps([{'price_buy':500,'terminal_name':'Area18 TDD'},{'price_buy':700,'terminal_name':'Orison'},{'price_buy':0,'terminal_name':'None'}])))
        text=slash(self.kb,'/base-stock My outpost | steel | 50');self.assertIn('Steel: 50 of 200 SCU, 150 to go; about 75,000 aUEC at Area18 TDD',text)
        text=slash(self.kb,'/base My outpost | 96');self.assertIn('160 SCU, 2 trips with 96 SCU',text);self.assertIn('no saved price for Quartz',text)
        self.assertEqual(bp.parse('what do I still need for my outpost?'),('need','outpost'));self.assertEqual(bp.reply(self.kb,('need','outpost'),spoken=True),'My outpost still needs 150 SCU of Steel, 10 SCU of Quartz.')
        slash(self.kb,'/base-stock My outpost | Steel | +150');slash(self.kb,'/base-need My outpost | Quartz | 0');self.assertIn('You have everything',slash(self.kb,'/base My outpost'));self.assertIn('1 of 1 materials ready',slash(self.kb,'/bases'))
        self.assertIn('Removed',slash(self.kb,'/base-remove My outpost'));self.assertIn('No base projects',slash(self.kb,'/bases'))

    def test_blueprint_ingredients(self):
        slash(self.kb,'/base-add Shop');text=slash(self.kb,'/base-blueprint Shop | test cooler | 10');self.assertIn('Agricium: 0 of 3.6 SCU',text);self.assertIn('Hadanite: 0 of 70 units',text);self.assertIn('Still to haul: 3.6 SCU',text)
        self.assertIn('0 of 7.2 SCU',slash(self.kb,'/base-blueprint Shop | test cooler | 10'))
        for bad in ('/base-blueprint Shop | bad item','/base-blueprint Shop | nothing here','/base-blueprint Shop | test cooler | 1.5'):self.assertIn('Advisor input',slash(self.kb,bad),bad)

    def test_bad_input(self):
        slash(self.kb,'/base-add Shop')
        for bad in ('/base Nope','/base-need Shop | Steel | -5','/base-need Shop | Steel | nan','/base-stock Shop | Steel | 5','/base-need Shop | Steel','/base Shop | 0','/base-add'):self.assertIn('Advisor input',slash(self.kb,bad),bad)


if __name__=='__main__':unittest.main()
