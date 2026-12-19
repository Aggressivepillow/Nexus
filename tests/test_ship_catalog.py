import json
import shutil
import tempfile
import unittest
from pathlib import Path
from sc_copilot.core import Knowledge
from sc_copilot.gameplay import command
from sc_copilot.player_tools import import_hangar
from sc_copilot.ship_catalog import by_class,live_line,ccu_value,ccu_hangar

FIXTURES=Path(__file__).resolve().parent/'fixtures'
# Field names and shapes as returned by api.star-citizen.wiki /api/vehicles (checked 2026-12-18).
SHIPS=[
    {'name':'Avenger Stalker','class_name':'AEGS_Avenger_Stalker_Display','msrp':60,'warbond_price':None,'shield_hp':4488,'health':11900},
    {'name':'Gladius','class_name':'AEGS_Gladius','msrp':90,'warbond_price':None,'shield_hp':4400,'health':10000},
    {'name':'Aurora MR','class_name':'RSI_Aurora_MR','msrp':30,'warbond_price':25,'shield_hp':1600,'health':5000},
    {'name':'Cutlass Black','class_name':'DRAK_Cutlass_Black','msrp':110,'warbond_price':100,'shield_hp':9000,'health':30000},
    {'name':'Mystery Prototype','class_name':'XNAA_Proto','msrp':None},
]


class CatalogTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup);self.root=Path(folder.name)
        self.kb=Knowledge(self.root/'kb.sqlite')
        with self.kb.connect() as db:
            for row in SHIPS:db.execute('INSERT INTO records VALUES (?,?,?,?,?)',('ships',row['name'],json.dumps({**row,'version':'v1'}),'fixture','v1'))

    def test_class_lookup(self):
        self.assertEqual(by_class(self.kb,'AEGS_Gladius')['name'],'Gladius')
        self.assertEqual(by_class(self.kb,'aegs_gladius')['name'],'Gladius')
        self.assertEqual(by_class(self.kb,'AEGS_Avenger_Stalker')['name'],'Avenger Stalker')   # Display variant as fallback.
        self.assertIsNone(by_class(self.kb,'ANVL_Unknown'));self.assertIsNone(by_class(self.kb,'bad name!'));self.assertIsNone(by_class(self.kb,None))

    def test_live_line(self):
        self.assertEqual(live_line(self.kb,{'ship_class':'AEGS_Gladius','shield_pct':50,'hull_pct':80}),
                         'Ship: Gladius, shields about 2,200 of 4,400 HP, hull about 8,000 of 10,000 HP (knowledge-base totals times live percentages; estimates).')
        self.assertIn('Ship: Gladius (',live_line(self.kb,{'ship_class':'AEGS_Gladius'}))
        self.assertIsNone(live_line(self.kb,{'ship_class':'ANVL_Unknown','shield_pct':5}))

    def test_ccu_value(self):
        text=ccu_value(self.kb,'Aurora MR','Cutlass Black')
        self.assertIn('Standard CCU Aurora MR → Cutlass Black: $80.00',text)
        self.assertIn('warbond CCU to Cutlass Black was listed at $70.00',text)
        self.assertIn('not worth more',ccu_value(self.kb,'Cutlass Black','Aurora MR'))
        self.assertIn('No pledge price',ccu_value(self.kb,'Aurora MR','Mystery Prototype'))
        self.assertIn('$80.00',command(self.kb,'/ccu-value Aurora MR | Cutlass Black'))
        self.assertIn('Use /ccu-value',command(self.kb,'/ccu-value Aurora MR'))

    def test_ccu_hangar_from_imported_pledges(self):
        self.assertIn('No imported pledges',ccu_hangar(self.kb,'Cutlass Black'))
        target=self.root/'shiplist.json';shutil.copy(FIXTURES/'hangarxplor-shiplist.json',target)
        import_hangar(self.kb,target)
        text=ccu_hangar(self.kb,'Gladius')
        lines=text.splitlines()
        self.assertEqual(lines[1],'- Aurora MR ($30.00, Standalone Ship - Aurora MR Warbond): $60.00')
        self.assertEqual(len([l for l in lines if l.startswith('- ')]),2)   # Two Aurora pledges; Cutlass is worth more.
        self.assertIn('No knowledge-base price for: Mystery Hull',text)
        self.assertIn('None of your imported ships',ccu_hangar(self.kb,'Aurora MR'))
        self.assertIn('Cutlass Black',command(self.kb,'/ccu-hangar Cutlass Black'))


if __name__=='__main__':unittest.main()
