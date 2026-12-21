import json,tempfile,unittest
from pathlib import Path
from sc_copilot.copilot_voice import route,wake_command
from sc_copilot.core import Knowledge
from sc_copilot.refuel_ask import parse,reply

FUEL='Services include: Refueling, Restocking.'


def loc(name,system='Stanton',parent='Stanton',kind='Manmade',description='',**extra):
    return {'name':name,'system':system+' System','parent':{'name':parent},'type':{'name':kind},'description':description,'version':'4.10.3-LIVE.1',**extra}


ROWS=[loc('Hurston',kind='Planet'),loc('Lorville',parent='Hurston',kind='LandingZone'),loc('Aberdeen',parent='Hurston',kind='Moon'),
      loc('Everus Harbor',parent='Hurston',description=FUEL),loc('HUR-L1 Green Glade Station',kind='Manmade_VisibleOnInteraction',description=FUEL),
      loc('HUR L1',kind='Asteroid',description='A rest stop is available for refueling.'),loc('Seraphim Station',parent='Crusader',description=FUEL),
      loc('Old Depot',parent='Hurston',description='Built to supply workers with fuel.'),loc('Pyro Gateway',description=FUEL),
      loc('Pyro Gateway',system='Nyx',parent='Nyx',description=FUEL),loc('Endgame',system='Pyro',parent='Pyro',description='Stop by this station for fuel, supplies.'),
      loc('Levski',system='Nyx',parent='Delamar',kind='LandingZone'),loc('Nowhere',system='Terra',parent='Terra')]
LIVE={'location_names':('Stanton','Hurston','Aberdeen')}


class RefuelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        path=Path(cls.tmp.name)/'kb.json';path.write_text(json.dumps({'locations':ROWS}))
        cls.kb=Knowledge(Path(cls.tmp.name)/'kb.sqlite3');cls.kb.ingest(path)
    def ask(self,text,values=LIVE,**kw):return reply(self.kb,parse(text),values,**kw)

    def test_parse(self):
        for text,place in (('Where can I refuel?',None),('nearest gas station',None),('Hey Nexus, find me a fuel station',None),('refuel stations in Pyro','pyro'),
                           ('where can I refuel near Lorville','lorville'),('where is the nearest refuel station in the Stanton system','stanton'),
                           ('closest place to refuel from here',None)):
            self.assertEqual(parse(text),{'place':place},text)
        for text in ('how is my fuel','how do I refuel my ship','what fuel does a cutlass use','where is my fuel gauge','where can I sell quantum fuel',
                     'show my fuel','low fuel','is there any fuel left','','x'*161,None):self.assertIsNone(parse(text),text)

    def test_same_planet_first_with_orbit_before_lagrange(self):
        text=self.ask('where can I refuel?')
        self.assertIn('Refuel stops around Hurston: Everus Harbor (at Hurston) or HUR-L1 Green Glade Station.',text);self.assertIn('no distances',text)
        self.assertNotIn('Old Depot',text);self.assertNotIn('Seraphim',text);self.assertNotIn('HUR L1',text)
        self.assertEqual(self.ask('where can I refuel near Lorville',{}),text)

    def test_system_here_and_unknowns(self):
        self.assertIn('in the Pyro system: Endgame.',self.ask('refuel stations in Pyro'))
        self.assertIn('in the Nyx system: Pyro Gateway.',self.ask('where can I refuel near Levski'))
        self.assertIn('2 more in my records',self.ask('refuel stations in Stanton',spoken=True))
        self.assertIn('right here',self.ask('where can I refuel',{'location_names':('Stanton','Hurston','Everus Harbor')}))
        self.assertIn('do not know where you are',self.ask('where can I refuel',{}))
        self.assertIn("don't know a place called Narnia",self.ask('where can I refuel near Narnia'))
        self.assertIn('more than one Pyro Gateway',self.ask('where can I refuel near Pyro Gateway'))
        self.assertIn('None of the stations',self.ask('where can I refuel near Nowhere'))
        with tempfile.TemporaryDirectory() as d:self.assertIn('no refuel stations',reply(Knowledge(Path(d)/'e.sqlite3'),{'place':None},LIVE))

    def test_voice_routing(self):
        self.assertEqual(route('where can I refuel?'),('refuel',{'place':None}))
        self.assertEqual(wake_command('where can I refuel'),'shortcut')
        self.assertEqual(wake_command('how is my fuel'),'status')


if __name__=='__main__':unittest.main()
