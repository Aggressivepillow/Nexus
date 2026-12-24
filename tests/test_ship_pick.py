import json,tempfile,unittest
from pathlib import Path
from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.ship_pick import facts,picks,rank_want,reply,want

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
                  'how much cargo does the Nomad hold','','x'*401,None):
            self.assertIsNone(want(q),q)

    def test_ranking_and_filters(self):
        self.assertEqual(self.names(Q),['Nomad','Avenger Titan','300i'])          # no concept, snub, ground, empty or $575 ship
        self.assertEqual(self.names('what is the best cargo ship')[:2],['Hull C','Liberator'])
        self.assertEqual(self.names('best starter ship for mining'),['Golem'])
        self.assertIsNone(self.names('best starter ship for racing'))
        self.assertIsNone(self.names(Q,version='9.9.9-LIVE.9'))

    def test_ranking_questions(self):
        for q,measure,job,weight,solo in (('best fighter','fight','combat','',False),('what is the best light fighter','fight','combat','light',False),
                ('best solo mining ship','ore','mining','',True),('what is the fastest ship','top speed',None,'',False),('fastest heavy fighter','top speed','combat','heavy',False),
                ('which ship has the longest quantum range','range',None,'',False),('ship with the most shields','shield',None,'',False),
                ('best ship for exploration','range','exploration','',False),('what is the best racer','scm','racing','',False),('best medical ship','medical','medical','',False),
                ('best interceptor','top speed','interception','',False),('best data running ship','top speed','data running','',False),('what ship should I buy for bounties','fight','combat','',False)):
            found=rank_want(q);self.assertIsNotNone(found,q)
            self.assertEqual((found[0],found[1] and found[1][0],*found[2:]),(measure,job,weight,solo),q)
        for q in ('best weapon for my fighter','best fighter loadout','best fighter pilot','best mining laser','fastest way to Pyro','best mission for combat',
                  'how do I fight a Hammerhead','what is the best mining location','best stealth ship','how fast is the Gladius','','x'*401,None):
            self.assertIsNone(rank_want(q),q)

    def test_rankings_use_one_stated_measure(self):
        def armed(name,role,dps,hull,shield,**extra):
            return ship(name,0,role,100,weaponry={'pilot_sustained_dps':dps},health=hull,shield_hp=shield,speed={'scm':200,'max':extra.pop('fast',1000)},agility={'pitch':60},**extra)
        kb=self.load([armed('Lite A','Light Fighter',100,100,100),armed('Lite B','Light Fighter',100,300,100,fast=1500),armed('Mid','Medium Fighter',500,500,500,crew={'min':2,'max':3}),
                      armed('Heavy','Heavy Fighter',900,900,900,quantum={'quantum_range':5e11}),armed('Heavy Wikelo War Special','Heavy Fighter',9000,900,900),
                      armed('Unarmed','Light Fighter',0,9000,9000),armed('No Price','Heavy Fighter',99999,900,900,msrp=None),
                      ship('Digger',0,'Light Mining',90,ore_capacity=32),ship('Rig',0,'Medium Mining',300,ore_capacity=96,crew={'min':4,'max':2}),
                      ship('Medic A',0,'Medical',90,max_medical_tier='T3',seating={'medical_beds':{'T3':6}}),ship('Medic B',0,'Medical',90,max_medical_tier='T2',seating={'medical_beds':{'T2':1}}),
                      ship('Broken Medic',0,'Medical',90,max_medical_tier='T9',seating=[])],'ranks')
        self.assertEqual(self.names('best fighter',kb),['Heavy','Mid','Lite B'])           # the strongest first, one of each class, no reward edition or NPC-only ship
        self.assertEqual(self.names('best light fighter',kb),['Lite B','Lite A'])
        self.assertEqual(self.names('best solo fighter',kb),['Heavy','Lite B'])
        self.assertEqual(self.names('what is the fastest ship',kb)[0],'Lite B')
        self.assertEqual(self.names('which ship has the longest quantum range',kb)[0],'Heavy')
        self.assertEqual(self.names('best mining ship',kb),['Rig','Digger']);self.assertEqual(self.names('best medical ship',kb),['Medic B','Medic A'])
        self.assertIsNone(self.names('best racing ship',kb));self.assertIsNone(self.names('best fighter',kb,version='9.9'))
        rows,note=picks(kb,'best fighter')
        self.assertIn('sustained weapon damage times hull plus shield health',note);self.assertIn('handling and price are not counted',note);self.assertNotIn('measure',note)
        self.assertIn('pilot sustained damage 100 per second; hull 300; shields 100',rows[-1][2]);self.assertIn('pledge $100',rows[-1][2]);self.assertNotIn('fly alone:',note)
        self.assertNotIn('minimum crew',picks(kb,'best mining ship')[0][0][2])               # 4 to 2 crew is a broken record

    def test_equal_ships_and_a_crew_are_pointed_out(self):
        # Answer check 2026-12-23: "the Titan has the least at 8 SCU" beside another 8 SCU ship, and the dearer of two equal miners first.
        rows,note=picks(self.kb,Q);self.assertIn('Exactly equal in this: 300i and Avenger Titan',note.replace('Avenger Titan and 300i','300i and Avenger Titan'));self.assertIn('no guesses about handling',note)
        kb=self.load([ship('Prospector',0,'Light Mining',175,ore_capacity=32),ship('Golem',0,'Starter / Light Mining',60,ore_capacity=32),ship('Mole',0,'Medium Mining',315,ore_capacity=96,crew={'min':3})],'mining')
        self.assertEqual(self.names('best solo mining ship',kb),['Golem','Prospector'])
        rows,note=picks(kb,'best mining ship');self.assertEqual(rows[0][1],'Mole');self.assertIn('crew of at least 3, so also name the best one to fly alone: Golem.',note)
        self.assertNotIn('fly alone:',picks(kb,'best solo mining ship')[1])
        crewed=[ship(f'Big {i}',1000-i,'Heavy Freight',500,crew={'min':4}) for i in range(5)]+[ship('Small',50,'Light Freight',90)]
        self.assertEqual(self.names('which ship has the most cargo space',self.load(crewed,'crewed')),['Big 0','Big 1','Big 2','Small'])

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
        long=Q+', one that I can fly on my own on quiet evenings and still sell later when I want something bigger'     # too many wishes for a fixed answer
        for provider in (Local(),Other()):
            reply=answer(long,self.kb,provider)
            self.assertIn('Cargo 24 SCU',seen[-1]);self.assertIn('Recommend only from these ships',seen[-1])
            self.assertNotIn('Liberator',seen[-1]);self.assertNotIn('Good starter cargo ship',seen[-1])
            self.assertIn('[1] Nomad — https://example.test/Nomad',reply);self.assertNotIn('Unverified',reply)

    def test_short_ship_questions_are_answered_from_the_records(self):
        class Never(Ollama):
            def chat(self,messages):raise AssertionError('asked the model')
        said=answer(Q,self.kb,Never())
        self.assertIn('most cargo first',said);self.assertIn('Nomad: 24 SCU',said);self.assertIn('$80 real money, no shop price',said);self.assertNotIn('Liberator',said)
        self.assertIsNone(reply(self.kb,'is the Avenger Titan a good starter ship'))      # about one named ship
        self.assertIsNone(reply(self.kb,'how much cargo does the Nomad hold'))
        self.assertIsNone(reply(self.kb,Q+' '+'x'*100))

    def test_equal_cheaper_and_crewed_ships_are_said_plainly(self):
        def armed(name,dps,hull,crew,price):
            return ship(name,0,'Light Fighter',price,weaponry={'pilot_sustained_dps':dps},health=hull,shield_hp=0,crew={'min':crew})
        kb=self.load([armed('Twin Seat',100,900,2,200),armed('Solo',200,100,1,90),armed('Tank',10,800,1,70)],'fighters')
        said=reply(kb,'best light fighter')
        self.assertIn('the Twin Seat, 100 gun damage a second, 900 hull and shields',said);self.assertIn('It needs a crew of 2. Flying alone, take the Solo',said)
        self.assertEqual(said.count('Solo'),1)
        kb=self.load([ship('Prospector',0,'Light Mining',175,ore_capacity=32),ship('Golem',0,'Starter / Light Mining',60,ore_capacity=32)],'mining')
        self.assertIn('are equal for ore space: 32 SCU of ore. The Golem is the cheaper one, $60 real money',reply(kb,'best solo mining ship'))

    def test_other_questions_keep_text_search(self):
        seen=[]
        class Other:
            def chat(self,messages):seen.append(messages[-1]['content']);return 'ok'
        answer('tell me about Liberator lore',self.kb,Other());self.assertIn('Liberator starter cargo ship',seen[-1])


if __name__=='__main__':unittest.main()
