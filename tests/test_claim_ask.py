import json,tempfile,unittest
from pathlib import Path
from sc_copilot.claim_ask import parse,reply
from sc_copilot.copilot_voice import route
from sc_copilot.core import Knowledge

SHIPS=[{'name':'Gladius','class_name':'AEGS_Gladius','insurance':{'claim_time':5.83,'expedite_time':1.94,'expedite_cost':2335},'version':'4.10.3-LIVE.1'},
       {'name':'Gladius','class_name':'AEGS_Gladius','insurance':{'claim_time':99},'version':'4.9.0-LIVE.1'},
       {'name':'Carrack','class_name':'ANVL_Carrack','insurance':{'claim_time':48.3},'version':'4.10.3-LIVE.1'},
       {'name':'Idris','class_name':'AEGS_Idris','insurance':None,'version':'4.10.3-LIVE.1'}]


class ClaimTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'kb.json';path.write_text(json.dumps({'ships':SHIPS}));self.kb=Knowledge(Path(tmp.name)/'kb.sqlite3');self.kb.ingest(path)
    def ask(self,text,values=None,**kw):return reply(self.kb,parse(text),values,**kw)

    def test_parse(self):
        for text in ('how long is the claim on my Gladius?','how much does it cost to expedite a Carrack claim','claim time for this ship','how long does insurance take'):
            self.assertIsNotNone(parse(text),text)
        for text in ('what is LTI insurance','how long until I claim my reward','what is a mining claim','where do I claim my ship','claim my ship','how much does a Gladius cost','/claim-set x','',None):
            self.assertIsNone(parse(text),text)
        self.assertEqual(route('how long is the claim on my Gladius')[0],'claim')

    def test_replies(self):
        text=self.ask('how long is the claim on my Gladius?')
        self.assertIn('Claiming the Gladius in its factory setup is free and takes about 6 minutes.',text);self.assertNotIn('2,335',text);self.assertIn("can't pay to speed that up",text)   # removed in Alpha 4.8;self.assertIn('4.10.3',text)
        self.assertIn('takes about 48 minutes. Since Alpha 4.8',self.ask('claim time for a Carrack',spoken=True))
        self.assertIn('Gladius',self.ask('claim time for this ship',{'ship_class':'AEGS_Gladius'}))
        self.assertIn('Which ship?',self.ask('claim time for this ship',{}));self.assertIn('no claim time',self.ask('claim time for the Idris'))
        self.assertIn('one ship at a time',self.ask('claim time for a Gladius and a Carrack'))


if __name__=='__main__':unittest.main()
