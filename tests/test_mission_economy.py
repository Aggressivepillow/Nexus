import json,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
from sc_copilot.core import Knowledge
from sc_copilot.mission_economy import chain,cargo,equipment_budget,shortlist,profession
from sc_copilot.player_tools import player_records
from sc_copilot.gameplay import command

class MissionEconomyTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.kb=Knowledge(self.root/'db.sqlite')
        base=dict(title='Salvage A',uuid='m1',version='v',released=True,illegal=False,not_for_release=False,work_in_progress=False,faction={'name':'Guild'},min_standing=10,max_standing=20,min_crime_stat=0,max_crime_stat=0,has_prerequisites=False,has_chain=False,once_only=False,star_systems=['Stanton'],reward_min=100,reward_currency='UEC')
        quote=lambda price:dict(game_version='v',terminal_name='One',terminal_id=1,price_buy=price,date_updated=datetime.now(timezone.utc).isoformat())
        port=lambda n:dict(name=n,type='Shield',editable=True,sizes={'min':1,'max':1},compatible_types=[{'type':'Shield'}],port_tags=[],equipped_item_uuid='A')
        item=lambda n,price:dict(name=n,uuid=n,type='Shield',version='v',size=1,required_tags=[],uex_prices={'purchase':[quote(price)]})
        self.data={'missions':[base,dict(base,title='Salvage Unknown',uuid='m2',min_standing={'min_reputation':5},max_standing=None,reward_currency=None),dict(base,title='Salvage Old',version='old'),dict(base,title='Salvage Illegal',illegal=True)],'ships':[dict(name='Test',version='v',ports=[port('L'),port('R')])], 'items_Shield':[item('A',10),item('B',20)]}
        p=self.root/'data.json';p.write_text(json.dumps(self.data));self.kb.ingest(p)
    def test_shortlist(self):
        player_records(self.kb,'standing','Guild','15');r=shortlist(self.kb,'salvage','v','Stanton','0');self.assertIn('2 matched',r);self.assertIn('recorded checks matched: 1',r);self.assertIn('upper standing bound',r);self.assertIn('unknown currency or amount',r);self.assertNotIn('Salvage Old',r);self.assertNotIn('Salvage Illegal',r)
        self.assertIn('crime stat outside bounds',shortlist(self.kb,'salvage','v','Stanton','1'));self.assertIn('0 matched',shortlist(self.kb,'salvage','v','Pyro','0'))
    def test_standing_blocks(self):
        player_records(self.kb,'standing','Guild','25');self.assertIn('above standing maximum',shortlist(self.kb,'salvage','v','any','0'));self.assertIn('whole number',command(self.kb,'/mission-shortlist salvage | v | any | 0.5'))
    def test_chain(self):
        task=lambda n,o,d,m,net,requires=[],confirmed=True:dict(name=n,origin=o,destination=d,minutes=m,net=net,requires=requires,confirmed=confirmed)
        obj={'start':'A','minutes':20,'return':True,'legs':[['C','A',3],['B','A',4]],'tasks':[task('one','A','B',5,100),task('two','B','C',6,200,['one']),task('unknown','A','A',1,999,confirmed=False)]}
        self.assertIn('one → two; 14 min',chain(obj));self.assertIn('net estimate 300',chain(obj));obj['legs'].pop(0);self.assertIn('one; 9 min',chain(obj));obj['tasks'][0]['requires']=['two'];self.assertRaises(ValueError,chain,obj)
    def test_cargo(self):
        obj={'capacity':5,'budget':30,'fees':2,'items':[dict(name='A',buy=10,sell=20,stock=5,demand=5),dict(name='B',buy=4,sell=9,stock=5,demand=5)]}
        r=cargo(obj);self.assertIn('1 SCU A, 4 SCU B',r);self.assertIn('net 28',r);obj['fees']=30;self.assertIn('no profitable purchase',cargo(obj));obj['items'][1]['stock']=True;self.assertRaises(ValueError,cargo,obj)
    def test_cargo_profitability_and_capital_metrics(self):
        obj={'capacity':8,'budget':30,'fees':2,'items':[dict(name='A',buy=10,sell=20,stock=1,demand=1),dict(name='B',buy=4,sell=9,stock=4,demand=4)]}
        r=cargo(obj)
        for text in ('Gross estimated proceeds 56','total capital committed 28','remaining budget 2','unused cargo 3 SCU','break-even proceeds 28','return on committed capital 100.00%','net sales margin 50.00%'):
            self.assertIn(text,r)
        obj['fees']=30
        r=cargo(obj)
        for text in ('no profitable purchase','total capital committed 0','remaining budget 30','unused cargo 8 SCU','return on committed capital not applicable','net sales margin not applicable'):
            self.assertIn(text,r)

    def test_spread_conflicting_terminals_and_quote_age(self):
        from sc_copilot.mission_tools import spread
        from time import time
        now=time()
        buy=dict(commodity_name='Gold',terminal_name='A',game_version='v',price_buy=2,scu_buy=10,date_modified=now-7200)
        sell=dict(commodity_name='Gold',terminal_name='B',game_version='v',price_sell=4,scu_sell=10)
        r=spread([buy,dict(buy,terminal_name=' a '),sell],'Gold','v',10,100,0)
        self.assertEqual(r.count('→'),1)
        self.assertIn('buy 2.0h old, sell age unknown',r)
        r=spread([buy,dict(buy,price_buy=1),sell],'Gold','v',10,100,0)
        self.assertIn('Excluded 1 conflicting terminal',r)
        self.assertNotIn('→',r)
        r=spread([buy,dict(sell,date_modified=now+3600)],'Gold','v',10,100,0)
        self.assertIn('future timestamp; freshness unknown',r)
        with self.assertRaises(ValueError):spread([buy,sell],'Gold','Unknown',10,100,0)

    def test_equipment_budget(self):
        obj={'ship':'Test','days':30,'budget':30,'groups':[dict(port=n,kind='Shield',candidates=[dict(item='A',score=1),dict(item='B',score=3)]) for n in ('L','R')]}
        r=equipment_budget(self.kb,obj);self.assertIn('score 4',r);self.assertIn('30.00',r);obj['budget']=19;self.assertIn('No complete',equipment_budget(self.kb,obj));obj['groups'][0]['candidates'][0]['item']='invalid';self.assertRaises(ValueError,equipment_budget,self.kb,obj)
    def test_profession(self):
        self.assertIn('Stock snapshot',profession(self.kb,'salvage','Test'));self.assertIn('Advisor input:',command(self.kb,'/profession-plan invalid | Test'))
