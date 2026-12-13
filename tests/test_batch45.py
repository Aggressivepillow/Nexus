import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from sc_copilot.core import Knowledge
from sc_copilot.delta import generate_delta,manifest,apply_delta
from sc_copilot.gameplay import command
from sc_copilot.optimizer import select_combination

class Batch45Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.root=Path(tmp.name)
    def knowledge(self,name,data):
        kb=Knowledge(self.root/(name+'.sqlite')); p=self.root/(name+'.json'); p.write_text(json.dumps(data)); kb.ingest(p); return kb
    def test_optimizer_exact_and_infeasible(self):
        groups=[[('A',5,True),('B',10,False)],[('C',5,True),('D',8,False)]]
        self.assertEqual(select_combination(groups,13),((('A',5,True),('D',8,False)),13))
        self.assertIsNone(select_combination(groups,99))
        with patch('sc_copilot.optimizer.MAX_COMBINATIONS',3):
            with self.assertRaises(ValueError): select_combination(groups,10)
    def test_stock_reconciliation(self):
        ports=[{'name':p,'editable':True,'sizes':{'min':1,'max':1},'compatible_types':[{'type':'PowerPlant'}],'port_tags':[],'editable_children':True,'ports':[],'equipped_item_uuid':'a'} for p in ('one','two')]
        parts=[{'name':n,'uuid':u,'type':'PowerPlant','size':s,'version':'v','required_tags':[],'power_plant':{'power_segment_generation':v}} for n,u,s,v in [('A','a',1,5),('B','b',1,8),('Big','c',2,90)]]
        kb=self.knowledge('fit',{'ships':[{'name':'Test','version':'v','power':{'generation_segments':12},'ports':ports}],'items_PowerPlant':parts})
        result=command(kb,'/generation-plan Test | 14 | 0')
        self.assertIn('estimated generation 15',result); self.assertNotIn('Big',result); self.assertIn('Nothing saved',result)
    def test_delta_roundtrip(self):
        base=self.knowledge('base',{'ships':[{'name':'A'}],'locations':[{'name':'B'}]})
        updated=self.knowledge('next',{'ships':[{'name':'C'}],'new':[{'name':'D'}]})
        output=self.root/'delta.json'; base.remember('q','a'); result=generate_delta(base,updated,output)
        self.assertEqual(result['categories'],3); self.assertEqual(result['sha256'],hashlib.sha256(output.read_bytes()).hexdigest())
        apply_delta(base,output,result['sha256']); self.assertEqual(manifest(base),manifest(updated)); self.assertEqual(base.history(),[('q','a')])
        self.assertIsNone(generate_delta(base,updated,self.root/'none.json'))
        self.assertFalse((self.root/'none.json').exists())
    def test_delta_size_rollback(self):
        a=self.knowledge('a',{'ships':[{'name':'A'}]}); b=self.knowledge('b',{'ships':[{'name':'B'}]})
        out=self.root/'delta.json'; out.write_text('prior')
        with patch('sc_copilot.delta.LIMIT',10):
            with self.assertRaises(ValueError): generate_delta(a,b,out)
        self.assertEqual(out.read_text(),'prior'); self.assertFalse(list(self.root.glob('.delta-*')))
    def test_neural_invocation_and_audio(self):
        import wave
        from sc_copilot.neural import invocation,validate_wav,model_for_persona
        exe=self.root/'piper.exe'; exe.touch(); voice=self.root/'model.onnx'; voice.touch(); Path(str(voice)+'.json').touch()
        output=self.root/'audio.wav'; program,args,data=invocation(exe,voice,output,'hello\nworld')
        self.assertEqual(program,str(exe.resolve()))
        self.assertEqual(args,['-m',str(voice.resolve()),'-f',str(output.resolve())])
        self.assertEqual(data,b'hello world\n')
        with wave.open(str(output),'wb') as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(16000);f.writeframes(b'\0\0'*100)
        self.assertEqual(validate_wav(output),output)
        with self.assertRaises(ValueError):invocation(exe,voice,output,'test')
        self.assertEqual(model_for_persona({'piper_model':'a','piper_military':'b'},'military'),'b')
        self.assertEqual(model_for_persona({'piper_model':'a'},'technical'),'a')
    def test_bad_audio(self):
        import wave
        from sc_copilot.neural import validate_wav
        output=self.root/'audio.wav'
        with wave.open(str(output),'wb') as f:f.setnchannels(2);f.setsampwidth(2);f.setframerate(16000);f.writeframes(b'\0'*8)
        with self.assertRaises(ValueError):validate_wav(output)
    def test_briefing_goal_and_state(self):
        from sc_copilot.core import answer
        from sc_copilot.intelligence import preferences
        kb=self.knowledge('brief',{'ships':[{'name':'A','version':'4.0-LIVE.12345'}]}); preferences(kb,'goal','trade'); preferences(kb,'ship','A')
        msg=answer('/briefing',kb,None,'Log: readable; build ID: 67890')
        self.assertIn('player-declared',msg); self.assertIn('differs',msg); self.assertIn('Verify stock',msg)
    def test_hold_key_non_windows(self):
        from sc_copilot.hotkey import hold_key_down
        with patch('sc_copilot.hotkey.sys.platform','linux'):self.assertFalse(hold_key_down())
