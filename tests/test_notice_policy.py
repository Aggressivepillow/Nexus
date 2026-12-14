import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge,Ollama,answer
from sc_copilot.intelligence import preferences
from sc_copilot.hangar_availability import record,expiry_notices
from sc_copilot.notice_policy import fresh_notices,may_speak,spoken_summary
from sc_copilot.completion import recommend
from sc_copilot.expedition_register import save,advance
from sc_copilot.scenario_templates import example


class NoticePolicyTests(unittest.TestCase):
    def test_priorities_and_dedup(self):
        notices={'survey:1':'Survey','condition:2':'Condition','threat:1':'Concern','availability:1':'Expiry'}
        fresh,seen,omitted=fresh_notices(notices,set())
        self.assertEqual(fresh,['Concern','Condition','Expiry','Survey'])
        self.assertEqual(omitted,0)
        self.assertIn('3 additional',spoken_summary(fresh))
        self.assertEqual(fresh_notices(notices,seen)[0],[])

    def test_limit_and_audio_admission(self):
        fresh,seen,omitted=fresh_notices({f'claim:{i}':'Claim' for i in range(50)},set())
        self.assertEqual((len(fresh),len(seen),omitted),(40,50,10))
        self.assertIn('49 additional',spoken_summary(fresh,omitted))
        opts=dict(enabled=True,visible=True,busy=False,recording=False,transcribing=False,wake=False,conversation=False,speech=False,dialogue=False)
        self.assertTrue(may_speak(**opts))
        for k,v in opts.items():
            self.assertFalse(may_speak(**{**opts,k:not v}))

    def test_shared_speech_cooldown_and_draft(self):
        from sc_copilot.notice_policy import NoticeSpeechGate
        gate=NoticeSpeechGate()
        opts=dict(enabled=True,visible=True,busy=False,recording=False,transcribing=False,wake=False,conversation=False,speech=False,dialogue=False)
        self.assertFalse(gate.admit(100,**opts,draft=True))
        self.assertIsNone(gate.next_allowed)
        self.assertTrue(gate.admit(100,**opts))
        self.assertFalse(gate.admit(101,**opts))
        self.assertFalse(gate.admit(129.999,**opts))
        self.assertFalse(gate.admit(130,**{**opts,'recording':True}))
        self.assertFalse(gate.admit(130,**opts,draft=True))
        self.assertEqual(gate.next_allowed,130)
        self.assertTrue(gate.admit(130,**opts))
        self.assertFalse(gate.admit(131,**opts))
        self.assertFalse(gate.admit(float('nan'),**opts))

    def test_availability_expiry_exact_ship(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            with kb.connect() as db:
                db.execute('CREATE TABLE hangar (id INTEGER PRIMARY KEY,name TEXT,location TEXT)')
                db.execute("INSERT INTO hangar VALUES (1,'Example ship','Port')")
            record(kb,'1','available','10',now=1000)
            self.assertEqual(expiry_notices(kb,'Example ship',now=1299),{})
            self.assertEqual(len(expiry_notices(kb,'Example ship',now=1300)),1)
            self.assertEqual(expiry_notices(kb,'Other ship',now=1300),{})
            self.assertEqual(expiry_notices(kb,'Example ship',now=1600),{})

    def test_recommend_active_expedition_only(self):
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            save(kb,'Trip','Example B',json.loads(example('/expedition-plan')))
            self.assertNotIn('Active manual expedition Trip',recommend(kb))
            advance(kb,'Trip','start')
            self.assertIn('Active manual expedition Trip: review step 1',recommend(kb))
            advance(kb,'Trip','confirm',1)
            self.assertNotIn('Active manual expedition Trip',recommend(kb))

    def test_active_mission_reminder_lifecycle(self):
        from sc_copilot.completion import local_notices
        from sc_copilot.gameplay import command
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            command(kb,'/mission-add Example mission | 100 | 5 | Example faction')
            def missions():
                return {k:v for k,v in local_notices(kb).items() if k.startswith('mission:')}
            self.assertEqual(missions(),{})
            command(kb,'/mission-state 1 | active')
            first=missions()
            self.assertEqual(len(first),1)
            self.assertIn('Example mission',next(iter(first.values())))
            self.assertEqual(first,missions())
            self.assertEqual(fresh_notices(first,set(first))[0],[])
            command(kb,'/mission-state 1 | completed')
            self.assertEqual(missions(),{})

    def test_private_disables_optional_model_tools(self):
        class Fake(Ollama):
            def chat(self,messages):return 'Fixture response'
        with tempfile.TemporaryDirectory() as d:
            kb=Knowledge(Path(d)/'kb.sqlite')
            preferences(kb,'tools','on');preferences(kb,'private','on')
            with patch('sc_copilot.sprint.model_evidence',side_effect=AssertionError('no advisor call')):
                self.assertIn('Fixture response',answer('Explain a hypothetical concept',kb,Fake()))
            self.assertEqual(kb.history(),[])
