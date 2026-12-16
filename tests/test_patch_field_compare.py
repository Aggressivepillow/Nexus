import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.patch_field_compare import compare

class FieldCompareTests(unittest.TestCase):
    def test_exact_identity_and_raw_differences(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            def add(version,title,uid,**fields):
                row={'name':title,'version':version,'uuid':uid,**fields}
                with kb.connect() as db:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',title,json.dumps(row),'fixture',version))
            add('v1','Ship A','x',shield={'health':100},ports=['A'],enabled=True,cargo=None)
            add('v2','Ship B','x',shield={'health':120},ports=['B'],enabled=1,newfield=0)
            add('v2','Ship A','other',shield={'health':999})
            result=command(kb,'/patch-field-compare ships | v1 | v2 | Ship A')
            self.assertIn('Ship A [v1] → Ship B [v2]',result)
            self.assertIn('shield / health (changed): 100 → 120',result)
            self.assertIn('enabled (changed): true → 1',result)
            self.assertIn('cargo (reference only): null → [not recorded]',result)
            self.assertIn('list content/order differs',result)
            self.assertNotIn('999',result)
            self.assertNotIn('version (changed)',result)
            add('v2','Ambiguous','x')
            with self.assertRaisesRegex(ValueError,'ambiguous'):compare(kb,'ships','v1','v2','Ship A')
