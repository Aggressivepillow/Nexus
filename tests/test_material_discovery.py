import json,tempfile,unittest,time
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.material_discovery import report
from sc_copilot.community_cache import save_quotes

class MaterialDiscoveryTests(unittest.TestCase):
    def test_sources_and_exact_patch(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            def add(cat,title,v,**body):
                with kb.connect() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(cat,title,json.dumps(body),'fixture',v))
            add('commodities_index','Example','v1',uuid='a',requested_version='v1',version='v1',instability=2)
            add('blueprints_index','Crafted A','v1',requested_version='v1',version='v1',ingredients=[{'commodity':{'name':'Example'}}])
            add('locations','Named Lead','v1',version='v1',resources=['Example'])
            add('locations','Generic Lead','v1',version='v1',has_resources=True)
            add('locations','Old Lead','v2',version='v2',resources=['Example'])
            now=time.time()
            def quote(terminal,version,stamp,price):
                return {'commodity_name':'Example','terminal_name':terminal,'game_version':version,'price_buy':price,'scu_buy':20,'date_modified':stamp}
            save_quotes(kb,'Example',[quote('Recent Terminal','v1',now-30,5),quote('Old Terminal','v1',now-4000,2),quote('Other Patch','v2',now-30,1),quote('Conflict','v1',now-30,5),quote('Conflict','v1',now-20,6)],now=now)
            result=report(kb,'v1','Example',now=now)
            for value in ('instability: 2','Crafted A','Named Lead','Recent Terminal','1 conflicting terminal','1 locations have a general resource flag'):
                self.assertIn(value,result)
            for value in ('Generic Lead','Old Lead','Old Terminal','Other Patch','Conflict:'):
                self.assertNotIn(value,result)
            self.assertIn('Material discovery:',command(kb,'/material-discovery v1 | Example'))
