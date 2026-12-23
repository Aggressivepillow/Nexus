import json,tempfile,unittest
from pathlib import Path
from sc_copilot.copilot_voice import route,wake_command
from sc_copilot.core import Knowledge
from sc_copilot.service_ask import parse,reply
from test_refuel_ask import loc

ROWS=[loc('Hurston',kind='Planet'),loc('Lorville',parent='Hurston',kind='LandingZone',description='A company town.'),
      loc('Everus Harbor',parent='Hurston',description='Services like: Refueling, Restocking, Food, a Clinic, and Habs.'),
      loc('HUR-L1 Green Glade Station',kind='Manmade_VisibleOnInteraction',description='Ship Weapons, a Clinic, and Habs. Also features a Refinery.'),
      loc('CRU-L1 Ambitious Dream Station',kind='Manmade_VisibleOnInteraction',description='Also features a Refinery.'),
      loc('WIP Refinery_0001',description='WIP Refinery Description'),loc('Rayari Lab',parent='Hurston',kind='Outpost',description='Medical research near a hospital.'),
      loc('Hidden',parent='Hurston',description='a Clinic',hide_in_starmap=True),loc('Checkmate',system='Pyro',parent='Pyro',description='Dilapidated.')]
LIVE={'location_names':('Stanton','Hurston','Lorville')}


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        path=Path(cls.tmp.name)/'kb.json';path.write_text(json.dumps({'locations':ROWS}))
        cls.kb=Knowledge(Path(cls.tmp.name)/'kb.sqlite3');cls.kb.ingest(path)
    def ask(self,text,values=LIVE,**kw):return reply(self.kb,parse(text),values,**kw)

    def test_parse(self):
        for text,service,place in (('nearest clinic','clinic',None),('where can I get healed near Lorville?','clinic','lorville'),('where can I refine my ore','refinery',None),
                                   ('refineries in Stanton','refinery','stanton'),('nearest refinery to Area18','refinery','area18'),('where can I restock','restock',None),
                                   ('where can I buy ship weapons near microTech','ship weapons','microtech'),('find ship components','ship components',None)):
            self.assertEqual(parse(text),{'service':service,'place':place},text)
        for text in ('where is the refinery terminal','clinic missions','where can I sell ore','how do I heal','best medical ship','what is a refinery','','x'*161,None):
            self.assertIsNone(parse(text),text)

    def test_replies(self):
        text=self.ask('nearest clinic')
        self.assertIn('Clinics around Hurston: Everus Harbor (at Hurston) or HUR-L1 Green Glade Station.',text)
        for word in ('Rayari','Hidden'):self.assertNotIn(word,text)
        self.assertIn('no distances',text);self.assertIn('Cities have no service list',text)
        self.assertIn('Refineries in the Stanton system: CRU-L1 Ambitious Dream Station or HUR-L1 Green Glade Station.',self.ask('refineries in Stanton'))
        self.assertIn('lists a clinic',self.ask('nearest clinic',{'location_names':('Stanton','Hurston','Everus Harbor')}))
        self.assertIn('None of the stations',self.ask('any clinics in Pyro'))
        self.assertIn('do not know where you are',self.ask('nearest clinic',{}));self.assertIn("don't know a place",self.ask('nearest clinic to Narnia'))
        with tempfile.TemporaryDirectory() as d:self.assertIn('no clinics in my records',reply(Knowledge(Path(d)/'e.sqlite3'),{'service':'clinic','place':None},LIVE))

    def test_repair_stops(self):
        # Owner report 2026-12-21: "distance to repair stations around me" had no answer. Telemetry sends no position.
        for text in ("what's the distance to repair stations around me",'nearest repair station','where can I get my ship repaired','how far is the closest repair dock'):
            self.assertEqual(parse(text),{'service':'repair','place':None},text)
        for text in ('repair kit','how do I repair my ship','how far is Hurston'):self.assertIsNone(parse(text),text)
        said=self.ask('nearest repair station',spoken=True)
        self.assertTrue(said.startswith('Repair stops around Hurston: Everus Harbor (at Hurston).'),said)
        self.assertIn('rather than repairs',said);self.assertIn("can't measure exact distances",said)
        self.assertIn('Everus Harbor itself services ships',self.ask('where can I repair near Everus Harbor'))      # named, so the player need not be there
        self.assertIn('You are at Everus Harbor',self.ask('nearest repair station',{'location_names':('Stanton','Hurston','Everus Harbor')}))
        self.assertIn('None of the stations',self.ask('repair stations in Pyro'))

    def test_voice(self):
        self.assertEqual(route('nearest clinic'),('service',{'service':'clinic','place':None}));self.assertEqual(wake_command('where can I refine ore'),'shortcut')


if __name__=='__main__':unittest.main()
