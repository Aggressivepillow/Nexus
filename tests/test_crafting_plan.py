import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.crafting_plan import plan

class CraftPlanTests(unittest.TestCase):
    def test_explicit_units_inventory_and_version(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            row={'uuid':'x','name':'Example','version':'v1','requested_version':'v1','ingredients':[{'commodity':{'name':'Material A'},'amount':2,'unit':'kg'},{'commodity':{'name':'Material A'},'amount':1,'unit':'kg'}]}
            with kb.connect() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('blueprints_index','Example',json.dumps(row),'fixture','v1'))
            inventory=[{'name':'Material A','unit':'kg','quantity':4},{'name':'Material A','unit':'SCU','quantity':99}]
            result=plan(kb,'v1','Example','2',inventory)
            self.assertIn('Material A: 6 kg | 4 | 2',result)
            self.assertIn('Material A: 6 kg | 4 | 2',command(kb,'/craft-plan v1 | Example | 2 | '+json.dumps(inventory)))
            self.assertIn('withheld',plan(kb,'v2','Example','2',[]))
            with self.assertRaises(ValueError):plan(kb,'v1','Example','0',[])
            row['ingredients'][0]['quality']=500
            with kb.connect() as db:
                db.execute("DELETE FROM records WHERE category='blueprints_index'")
                db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('blueprints_index','Example',json.dumps(row),'fixture','v1'))
            self.assertIn('quality',plan(kb,'v1','Example','2',inventory))
