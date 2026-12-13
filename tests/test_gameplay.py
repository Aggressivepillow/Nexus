import json
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge, answer
from sc_copilot.gameplay import command, trade

class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(); p=Path(self.t.name)
        self.kb=Knowledge(p/'db.sqlite'); f=p/'data.json'
        f.write_text(json.dumps({'ships':[{'name':'Gladius','cargo_capacity':0,'shield_hp':50,'ports':[{'name':'Nose','type':'WeaponGun','editable':True,'sizes':{'min':3,'max':3}}]},{'name':'Arrow','cargo_capacity':None}], 'items_Shield':[{'name':'A','size':1,'shield':{'max_health':100,'regen_rate':8}},{'name':'B','size':1,'shield':{'max_health':200,'regen_rate':4}},{'name':'C','size':2,'shield':{'max_health':999}}], 'missions':[{'title':'Salvage A','released':True,'illegal':False,'reward_min':50},{'title':'Salvage B','released':True,'illegal':True,'reward_min':999}], 'items_WeaponMining':[{'name':'Laser','size':1}], 'items_SalvageHead':[{'name':'Head','size':2}]}));self.kb.ingest(f)
    def tearDown(self): self.t.cleanup()
    def test_ship_zero(self): self.assertIn('Cargo SCU: 0',command(self.kb,'/ship Gladius'))
    def test_compare_unknown(self): self.assertIn('Cargo SCU: unknown',command(self.kb,'/compare Gladius | Arrow'))
    def test_loadout(self): self.assertIn('Nose: WeaponGun S3',command(self.kb,'/loadout Gladius'))
    def test_rank(self):
        r=command(self.kb,'/rank shield | 1');self.assertLess(r.index('B: 200'),r.index('A: 100'));self.assertNotIn('C: 999',r)
    def test_missions(self):
        r=command(self.kb,'/missions salvage');self.assertIn('Salvage A',r);self.assertNotIn('Salvage B',r)
    def test_industry(self):
        self.assertIn('Laser',command(self.kb,'/mining 1'));self.assertIn('Head',command(self.kb,'/salvage 2'))
    def test_trade(self): self.assertIn('projected net: 10.00',trade('10','100','10','12','8'))
    def test_invalid_trade(self):
        for p in ('NaN','0','-1'):
            with self.assertRaises(ValueError):trade('10','100',p,'12','8')
    def test_hangar(self):
        self.assertIn('Gladius @ Area18',command(self.kb,'/hangar-add Gladius | Area18'));self.assertIn('Gladius',command(self.kb,'/hangar'));self.assertIn('empty',command(self.kb,'/hangar-remove 1'))
    def test_no_model_needed(self): self.assertIn('Cargo SCU: 0',answer('/ship Gladius',self.kb,None))
    def test_bad_input(self): self.assertIn('Advisor input',command(self.kb,'/ship missing'))
    def test_inventory(self):
        self.assertIn('Medpen: 5',command(self.kb,'/inventory-set Medpen | 5'));self.assertIn('Medpen: 2',command(self.kb,'/inventory-set medpen | 2'));self.assertIn('empty',command(self.kb,'/inventory-set Medpen | 0'))
    def test_market_format(self):
        from sc_copilot.market import format_prices
        rows=[{'commodity_name':'Gold','terminal_name':'A','price_buy':10,'price_sell':20,'game_version':'test','date_modified':1},{'commodity_name':'Other','terminal_name':'B','price_buy':1}]
        r=format_prices(rows,'Gold');self.assertIn('A: 10',r);self.assertIn('A: 20',r);self.assertNotIn('B:',r);self.assertIn('not guaranteed',r)
    def test_route_unknown(self): self.assertIn('Advisor input',command(self.kb,'/route A | B'))
