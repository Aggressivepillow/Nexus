import json,tempfile,unittest
from pathlib import Path
from sc_copilot import local_time as lt
from sc_copilot.copilot_voice import route,wake_command

T=1_800_000_000


class ParseTests(unittest.TestCase):
    def test_questions(self):
        for text,what,body,place in (
                ('is it night at Lorville?','state','Hurston','Lorville'),('Is it dark in New Babbage right now?','state','microTech','New Babbage'),
                ("what's the local time at Area18",'state','ArcCorp','Area 18'),('what time is it in Orison?','state','Crusader','Orison'),
                ('when is sunrise at Lorville?','rise','Hurston','Lorville'),('when does the sun set at Lorville','set','Hurston','Lorville'),
                ('how long until it gets dark at SM0-13?','set','microTech','Shubin Mining Facility SM0-13'),("when's the next sunset on Daymar?",'set','Daymar',None),
                ('is it night here?','state',None,None),('is it dark outside','state',None,None),('how long is a day on Daymar?','length','Daymar',None),
                ('is it day or night at Lorville?','state','Hurston','Lorville'),('Nexus, can you tell me if it is night at Lorville','state','Hurston','Lorville')):
            with self.subTest(text):self.assertEqual(lt.parse(text),{'what':what,'body':body,'place':place,'unknown':None})

    def test_sightings(self):
        for text,what in (('the sun is setting at Lorville','saw set'),('the sun just came up at Lorville','saw rise'),("it's sunset at Lorville now",'saw set'),
                          ('sunrise at Lorville right now','saw rise'),("the sun's going down at Lorville.",'saw set')):
            with self.subTest(text):self.assertEqual(lt.parse(text),{'what':what,'body':'Hurston','place':'Lorville','unknown':None})
        self.assertEqual(lt.parse('the sun is setting here')['what'],'saw set')
        self.assertNotIn('saw',lt.parse('is the sun setting at Lorville?')['what'])
        self.assertNotIn('saw',lt.parse("it's night at Lorville?")['what'])

    def test_other_talk_is_left_alone(self):
        for text in ('what time is it?','what time is it in London?','good night','how do I find Lorville at night?','turn on night vision','is it worth it','lights on',
                     'where is Lorville','the sun is setting','what a nice sunset','set the sun shade','how do I get to New Babbage','when is Invictus?','/local-time Lorville',
                     'is it dangerous at Lorville?','how long is the claim on my Gladius','I had a long day at Lorville','the day we met','',None):
            with self.subTest(text):self.assertIsNone(lt.parse(text))

    def test_places_without_figures_are_named(self):
        self.assertEqual(lt.parse('is it night at Checkmate?')['unknown'],'Checkmate');self.assertEqual(lt.parse('is it night on Pyro IV?')['unknown'],'Pyro IV')
        self.assertEqual(lt.parse('is it night at Everus Harbor?')['unknown'],'Everus Harbor');self.assertEqual(lt.parse('is it night at Foo Base?')['unknown'],'foo base')

    def test_uncertain_speech_never_saves_a_sighting(self):
        self.assertEqual(route('is it night at Lorville')[0],'sun');self.assertEqual(route('the sun is setting at Lorville')[0],'sighting')
        self.assertEqual(wake_command('is it night at Lorville',('unsure',)),'shortcut');self.assertIsNone(wake_command('the sun is setting at Lorville',('unsure',)))
        self.assertEqual(wake_command('the sun is setting at Lorville'),'deal')


class SunTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)/'sun.json'
    def say(self,text,now=T,values=None,**kw):return lt.reply(None,lt.parse(text),values,now=now,path=self.path,**kw)

    def test_no_guess_before_a_sighting(self):
        self.assertIn("don't know yet",self.say('is it night at Lorville?'));self.assertFalse(self.path.exists())
        self.assertIn('2 hours 29 minutes',self.say('how long is a day on Hurston?'))

    def test_forecast_after_a_sunset(self):
        self.assertIn('Got it: sunset at Lorville',self.say('the sun is setting at Lorville'))
        day=2.48*3600;text=self.say('is it night at Lorville?',T+600)
        self.assertIn("It's night at Lorville",text);self.assertIn('Give or take 5 minutes',text);self.assertIn('could have shifted it',text)
        self.assertIn("It's day at Lorville",self.say('is it night at Lorville?',T-600+day*40))
        self.assertIn('about 10 minutes',self.say('when is sunset at Lorville?',T-600+day*40))
        self.assertNotIn('patch',self.say('is it night at Lorville?',T+600,spoken=True))

    def test_places_east_see_the_sun_first(self):
        self.say('the sun is setting at Lorville');seen=lt.load(self.path)['Hurston']
        lorville,_,_=lt.sun('Hurston','Lorville',seen,T);edmond,_,_=lt.sun('Hurston','HDMS Edmond',seen,T)   # 2.34 degrees further east
        self.assertAlmostEqual(edmond-lorville,2.34,places=6);self.assertAlmostEqual(lorville,lt.horizon('Hurston','Lorville'),places=6)

    def test_daylight_length_follows_the_suns_height(self):
        self.assertGreater(lt.horizon('Hurston','Lorville'),95);self.assertLess(lt.horizon('Hurston','HDMS Oparei'),80)
        self.assertEqual(lt.horizon('Hurston','HDSF Rufus'),0.0);self.assertEqual(lt.horizon('Lyria','Shubin Processing Facility SPAL-21'),180.0)
        self.assertIn('never crosses',self.say('the sun is setting at HDSF Rufus'));self.assertFalse(self.path.exists())
        self.say('the sun is setting at Lorville');self.assertIn('always night',self.say('is it night at HDSF Rufus?'))

    def test_second_sighting_reports_the_shift(self):
        day=2.48*3600;self.say('the sun is setting at Lorville')
        self.assertIn('still holds',self.say('the sun is setting at Lorville',T+day*10+240));self.assertIn('dropped the old timing',self.say('the sun is setting at Lorville',T+day*20+1800))
        self.assertEqual(lt.load(self.path)['Hurston']['at'],T+day*20+1800)

    def test_old_sighting_is_called_old(self):
        self.say('the sun is setting at Lorville');self.assertIn('could be well off',self.say('is it night at Lorville?',T+20*86400,spoken=True))
        self.assertIn("don't know yet",self.say('is it night at Lorville?',T-7200))   # clock moved back

    def test_here_uses_the_live_location(self):
        here={'location_names':('Stanton','Hurston','Lorville')}
        self.say('the sun is setting here',values=here);self.assertIn('at Lorville',self.say('is it night here?',values=here))
        self.assertIn('depends on where',self.say('is it night here?',values={'location_names':('Stanton','Daymar')}));self.assertIn('Which place?',self.say('is it night here?'))

    def test_unknown_and_damaged(self):
        self.assertIn('station in space',self.say('is it night at Everus Harbor?'));self.assertIn("can't tell",self.say('is it night on Pyro IV?'))
        self.path.write_text(json.dumps({'format':lt.FORMAT,'bodies':{'Hurston':{'at':'x'},'Nope':{},'Daymar':{'at':1,'angle':1e9,'event':'set','place':'Kudre Ore'}}}))
        self.assertEqual(lt.load(self.path),{});self.path.write_text('{broken');self.assertEqual(lt.load(self.path),{})

    def test_tables(self):
        for body,(hours,tilt,width,places) in lt.BODIES.items():
            self.assertTrue(1<hours<8 and 0<tilt<15 and 0<width<4 and places)
            for name,(lat,lon) in places.items():
                self.assertTrue(-90<=lat<=90 and -180<=lon<=180);self.assertEqual(lt.find(name)[:2],(body,name))

    def test_command(self):
        with self.assertRaises(ValueError):lt.command(None,'/local-time')
        self.assertIn("can't tell",lt.command(None,'/local-time Nowhere'));self.assertIsNone(lt.command(None,'/other x'))


if __name__=='__main__':unittest.main()
