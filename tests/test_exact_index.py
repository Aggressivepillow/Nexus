import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.exact_index import exact_filter
from sc_copilot.gameplay import named

class ExactIndexTests(unittest.TestCase):
    def test_equivalent_candidates_and_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            kb=Knowledge(Path(folder)/'db.sqlite')
            with kb.connect() as db:
                for cat,title,ver in [('ships','Test Ship','v1'),('ships','Test Ship','v2'),('ships','Test Ship Extra','v1'),('items_Shield','Test Ship','v1'),('ships','Élan-X','v1'),('ships','A_B','v1')]:
                    db.execute('INSERT INTO records VALUES (?,?,?,?,?)',(cat,title,json.dumps({'name':title,'version':ver}),'fixture',ver))
                for cat in ('ships','items_Shield',None):
                    for title in ('Test Ship','TEST SHIP','Élan-X','A_B','not present'):
                        where=' WHERE lower(name)=lower(?)'
                        args=(title,)
                        if cat:
                            where+=' AND category=?';args+=(cat,)
                        extra,params=exact_filter(cat,title)
                        query='SELECT rowid FROM records'+where
                        baseline=db.execute(query+' ORDER BY rowid',args).fetchall()
                        actual=db.execute(query+extra+' ORDER BY rowid',(*args,*params)).fetchall()
                        self.assertEqual(baseline,actual)
            self.assertEqual(named(kb,'ships','Élan-X')['name'],'Élan-X')
            with self.assertRaises(ValueError):named(kb,'ships','Test Ship')
        self.assertEqual(exact_filter(name='Élan-X'),('',()))
        with self.assertRaises(ValueError):exact_filter('bad"category')
