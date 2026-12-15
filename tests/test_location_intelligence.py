import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.location_intelligence import lookup,find

class LocationIntelligenceTests(unittest.TestCase):
    def test_exact_patch_and_amenity(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            rows=[('Station A','v1',{'version':'v1','system':'Stanton','amenities':[{'display_name':'Commodity Trading'}],'parent':{'name':'Planet A'}}),
                  ('Station B','v2',{'version':'v2','amenities':['Commodity Trading']}),
                  ('Unverified','v1',{'amenities':['Commodity Trading']}),
                  ('Conflicting','v1',{'version':'v1','game_version':'v2','amenities':['Commodity Trading']})]
            with kb.connect() as db:
                for title,version,row in rows:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('locations',title,json.dumps(row),'fixture',version))
            result=find(kb,'v1','Commodity Trading')
            self.assertIn('1 exact recorded',result)
            self.assertIn('Station A',result)
            self.assertNotIn('Station B',result)
            self.assertNotIn('Unverified',result)
            self.assertNotIn('Conflicting',result)
            self.assertIn('Planet A',lookup(kb,'v1','Station A'))
            self.assertIn('No exact match',find(kb,'v1','Commodity'))
            self.assertIn('0 exact recorded',find(kb,'v1','Commodity Trading','Pyro'))
            self.assertIn('Station A',command(kb,'/find-facility v1 | Commodity Trading | Stanton'))
            self.assertIn('no fallback',lookup(kb,'v2','Station A'))
