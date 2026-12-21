import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.ship_pick import facts,picks,want

Q='what is a good starter ship for cargo'


def ship(name,cargo,role,price,**extra):
    return {'name':name,'cargo_capacity':cargo,'role':role,'msrp':price,'crew':{'min':1},'is_spaceship':True,
            'production_status':{'en_EN':'flight-ready'},'quantum':{'quantum_range':1000},'version':'4.10.3-LIVE.1',
            'web_url':'https://example.test/'+name.replace(' ','-'),**extra}


SHIPS=[ship('Nomad',24,'Starter / Light Freight',80),ship('Avenger Titan',8,'Light Freight',60),ship('300i',8,'Luxury Touring',60),
       ship('Golem',0,'Starter / Light Mining',60),ship('Liberator',400,'Light Carrier',575),ship('Hull C',4608,'Heavy Freight',500),
       ship('Concept Hauler',90,'Starter / Light Freight',50,production_status={'en_EN':'in-concept'}),
       ship('MPUV Tractor',16,'Light Freight',40,quantum={'quantum_range':None}),ship('Mule',1,'Light Freight',45,is_spaceship=False)]


class ShipPickTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.kb=self.load(SHIPS)
    def load(self,ships,name='kb'):
        lore=[{'name':'Liberator starter cargo ship','text':'A good starter ship for cargo','version':'4.10.3-LIVE.1'}]
        path=Path(self.tmp.name)/(name+'.json');path.write_text(json.dumps({'ships':ships,'galactapedia_details':lore,'missions':[{'title':'Good starter cargo ship','version':'4.10.3-LIVE.1'}]}))
        kb=Knowledge(Path(self.tmp.name)/(name+'.sqlite3'));kb.ingest(path);return kb
    def names(self,question,kb=None,**kw):
        found=picks(kb or self.kb,question,**kw);return [r[1] for r in found[0]] if found else None

    def test_questions(self):
        for q in (Q,'What is the best cargo ship?','recommend a good beginner ship','which ship should I buy for hauling','what starter ship has the most cargo'):
            self.assertIsNotNone(want(q),q)
        for q in ('best mission for my ship','what is the best ship weapon','what is a good shield for my cargo ship','whats the best cargo mission',
                  'best run from here with 96 SCU','is the first ship in the hangar ready for cargo','good trade route for my starter ship',
                  'what is the best fighter ship','how much cargo does the Nomad hold','','x'*401,None):
            self.assertIsNone(want(q),q)

    def test_ranking_and_filters(self):
        self.assertEqual(self.names(Q),['Nomad','Avenger Titan','300i'])          # no concept, snub, ground, empty or $575 ship
        self.assertEqual(self.names('what is the best cargo ship')[:2],['Hull C','Liberator'])
        self.assertEqual(self.names('best starter ship for mining'),['Golem'])
        self.assertIsNone(self.names('best starter ship for racing'))
        self.assertIsNone(self.names(Q,version='9.9.9-LIVE.9'))

    def test_newest_patch_wins(self):
        kb=self.load([ship('Nomad',99,'Starter',80,version='4.9.0-LIVE.1'),ship('Nomad',24,'Starter',80,version='4.10.0-LIVE.1')],'two')
        rows,_=picks(kb,Q);self.assertEqual([(r[1],r[4]) for r in rows],[('Nomad','4.10.0-LIVE.1')]);self.assertIn('Cargo 24 SCU',rows[0][2])

    def test_facts_survive_missing_fields(self):
        self.assertEqual(facts({'name':'X','crew':None,'uex_prices':[]}),'Cargo unknown.')
        self.assertIn('pledge price $80',facts(SHIPS[0]))

    def test_model_gets_ship_records_as_numbered_sources(self):
        seen=[]
        class Local(Ollama):
            def chat(self,messages):seen.append(messages[-1]['content']);return 'The Nomad [1] carries 24 SCU.'
        class Other:
            def chat(self,messages):seen.append(messages[-1]['content']);return 'The Nomad [1] carries 24 SCU.'
        for provider in (Local(),Other()):
            reply=answer(Q,self.kb,provider)
            self.assertIn('Cargo 24 SCU',seen[-1]);self.assertIn('Recommend only from these ships',seen[-1])
            self.assertNotIn('Liberator',seen[-1]);self.assertNotIn('Good starter cargo ship',seen[-1])
            self.assertIn('[1] Nomad — https://example.test/Nomad',reply);self.assertNotIn('Unverified',reply)

    def test_other_questions_keep_text_search(self):
        seen=[]
        class Other:
            def chat(self,messages):seen.append(messages[-1]['content']);return 'ok'
        answer('tell me about Liberator lore',self.kb,Other());self.assertIn('Liberator starter cargo ship',seen[-1])


if __name__=='__main__':unittest.main()
