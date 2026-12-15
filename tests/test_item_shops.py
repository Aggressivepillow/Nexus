import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.item_shops import report

class ItemShopTests(unittest.TestCase):
    def test_shop_provenance(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'kb.sqlite')
            with kb.connect() as db:
                for version,shop in [('v1','Shop A'),('v2','Shop B')]:
                    row={'name':'Example','version':version,'shops':[{'name':shop,'location':{'name':'Station A'}}]}
                    db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('items_Shield','Example',json.dumps(row),'fixture',version))
            result=command(kb,'/item-shops v1 | Example')
            self.assertIn('Shop A',result)
            self.assertIn('Station A',result)
            self.assertNotIn('Shop B',result)
            self.assertIn('do not establish',result)
            self.assertIn('absent or ambiguous',report(kb,'v3','Example'))
