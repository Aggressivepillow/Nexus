import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.situation_brief import brief,heads_up,hangar,LIGHT_LIMIT,FULL_LIMIT

NOW=1_000_000_000_000
LIVE={'ship_class':'Cutlass Black','shield_pct':82.4,'hull_pct':100.0,'hydrogen_fuel_pct':35.0,'quantum_fuel_pct':12.0,
      'location_names':('Stanton','Hurston','Lorville'),'jurisdiction':'Hurston Dynamics','armistice_zone':True,'crime_stat':0,
      'actor_uec_balance':125000,'qt_state':'traveling','qt_destination':'ARC-L1','qt_eta_s':42.0,
      'contract_title':'Deliver cargo','contract_total':3,'contract_done':1,'contract_objective':'Pick up 4 boxes',
      'contract_ends_ms':NOW+6*60000}


class BriefTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.kb=Knowledge(Path(self.temp.name)/'kb.sqlite')
    def tearDown(self):self.temp.cleanup()

    def test_full_brief_has_everything_and_fits(self):
        text=brief(LIVE,True,light=False,now_ms=NOW)
        for part in ('Cutlass Black','shields 82%','QT 12%','Lorville','armistice','no CrimeStat','quantum traveling to ARC-L1 ETA 42s',
                     'contract Deliver cargo 1/3','6 min left','Pick up 4 boxes','125,000 aUEC'):
            self.assertIn(part,text)
        self.assertLessEqual(len(text),FULL_LIMIT)

    def test_light_brief_keeps_heads_up_first(self):
        text=brief({**LIVE,'contract_objective':'x'*300},True,light=True,now_ms=NOW)
        self.assertLessEqual(len(text),LIGHT_LIMIT);self.assertTrue(text.startswith('Heads-up: Quantum fuel is at 12%'))

    def test_heads_up(self):
        items=heads_up(LIVE,True,now_ms=NOW)
        self.assertEqual(items[0],'Quantum fuel is at 12%; refuel before your next jump')
        self.assertIn('your contract has about 6 min left',items)
        self.assertIn('CrimeStat 3',' '.join(heads_up({'crime_stat':3},True)))
        self.assertIn('missile warning light is on',heads_up({'warning_missile':'WARNING_LIGHT_MINOR_ON'},True))
        self.assertEqual(heads_up({'shield_pct':90.0,'quantum_fuel_pct':80.0},True),[])
        self.assertEqual(heads_up(LIVE,False),[])
        self.assertLessEqual(len(heads_up({**LIVE,'hull_pct':5.0,'shield_pct':1.0,'crime_stat':2},True,now_ms=NOW)),3)
        # The player's own HUD limits apply, like the glance strip.
        self.assertEqual(heads_up({'quantum_fuel_pct':12.0},True,limits={'quantum_fuel_pct':10}),[])

    def test_hangar_and_no_telemetry(self):
        self.assertEqual(hangar(self.kb),'')
        with self.kb.connect() as db:
            db.execute('CREATE TABLE hangar (id INTEGER PRIMARY KEY, name TEXT NOT NULL, location TEXT NOT NULL)')
            db.executemany('INSERT INTO hangar(name,location) VALUES(?,?)',[(f'Ship {i}','Area18') for i in range(10)]+[('Ship 1','Lorville')])
        self.assertEqual(hangar(self.kb),'owns Ship 0, Ship 1, Ship 2, Ship 3, Ship 4, Ship 5, Ship 6, Ship 7 (+2 more)')
        self.assertTrue(brief({},False,self.kb).startswith('No live telemetry; owns Ship 0'))
        self.assertEqual(brief({},False),'')

    def test_untrusted_text_is_bounded(self):
        text=brief({'ship_class':'A\n'*500,'location_names':('B'*500,)},True,light=False)
        self.assertNotIn('\n',text);self.assertLessEqual(len(text),FULL_LIMIT)


class AnswerAwarenessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();p=Path(self.temp.name)
        self.kb=Knowledge(p/'kb.sqlite')
        (p/'d.json').write_text(json.dumps({'ships':[{'name':f'Ship{i}','description':'x'*900,'version':'t'} for i in range(6)]}))
        self.kb.ingest(p/'d.json')
    def tearDown(self):self.temp.cleanup()

    def run_answer(self,reply,**kwargs):
        seen=[]
        def chat(provider,messages):seen.append(messages);return reply
        with patch.object(Ollama,'chat',chat):result=answer('Tell me about Ship1 Ship2 cargo',self.kb,Ollama(),'ctx '*300,**kwargs)
        return result,seen[0] if seen else None

    def test_situation_is_always_in_light_prompt_and_heads_up_reaches_player(self):
        text=brief(LIVE,True,light=True,now_ms=NOW);items=tuple(heads_up(LIVE,True,now_ms=NOW))
        result,messages=self.run_answer('Ship1 carries cargo [1].',situation=text,heads_up=items)
        self.assertIn('Lorville',messages[1]['content'][:2000]);self.assertIn('Heads-up',messages[0]['content'])
        self.assertIn('Heads-up: Quantum fuel is at 12%',result)

    def test_no_duplicate_when_model_mentions_it(self):
        items=('Quantum fuel is at 12%; refuel before your next jump',)
        result,_=self.run_answer('Ship1 [1]. Also, quantum fuel is low.',situation='Heads-up: x',heads_up=items)
        self.assertNotIn('\nHeads-up:',result)

    def test_heads_up_also_on_offline_fallback(self):
        with patch.object(Ollama,'chat',side_effect=OSError('down')):
            result=answer('Tell me about Ship1',self.kb,Ollama(),'',heads_up=('Hull is at 20%',))
        self.assertIn('Offline search results',result);self.assertIn('Heads-up: Hull is at 20%.',result)

    def test_no_situation_no_change(self):
        result,messages=self.run_answer('Ship1 [1].')
        self.assertNotIn('Player situation',messages[1]['content']);self.assertNotIn('Heads-up',result)


if __name__=='__main__':unittest.main()
