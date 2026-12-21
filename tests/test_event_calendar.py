"""Seasonal events: fixed holidays, usual windows, the player's own dates and the launch line."""
import json,tempfile,unittest
from datetime import date
from pathlib import Path
from sc_copilot import event_calendar as ev
from sc_copilot.copilot_voice import route,wake_command
from sc_copilot.core import Knowledge

XMAS=date(2026,12,21)


class CalendarTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)/'kb.json';path.write_text(json.dumps({'missions':[{'title':'Luminalia Gift Run','version':'v1'},{'title':'Haul Ore','version':'v1'}]}));self.kb=Knowledge(Path(tmp.name)/'kb.sqlite3');self.kb.ingest(path)
    def ask(self,text,today=XMAS,**kw):return ev.reply(self.kb,ev.parse(text),today=today,**kw)

    def test_parse(self):
        for text,name in (('what events are coming up?',None),('any in-game events right now',None),('events calendar',None),('when is the IAE?','Intergalactic Aerospace Expo'),('when does fleet week start','Invictus Launch Week'),
                          ('any luminalia missions?','Luminalia'),('is XenoThreat on right now?','XenoThreat'),('when is halloween','Day of the Vara')):
            asked=ev.parse(text);self.assertIsNotNone(asked,text);self.assertEqual(asked['event'],name,text);self.assertEqual(route(text)[0],'events',text)
        self.assertEqual(ev.parse('are there XenoThreat contracts'),{'event':'XenoThreat','jobs':True})
        for text in ('what is the best fighter','any xenothreat bounty missions','seat and gameplay events','what happened at the event horizon','I bought the Invictus paint','/events','',None):self.assertIsNone(ev.parse(text),text)
        self.assertEqual(wake_command('what events are coming up',('uncertain',)),'shortcut')

    def test_fixed_and_usual_dates_are_told_apart(self):
        self.assertIn('Luminalia is December 22, tomorrow.',self.ask('when is luminalia'));self.assertIn('Luminalia is today',self.ask('when is luminalia',date(2026,12,22)))
        self.assertIn('February 11, 2027',self.ask('when is coramor'))
        text=self.ask('when is the iae');self.assertIn('usually falls within November 13 to December 5, 2027',text);self.assertIn('November 13 to 27, 2026',text);self.assertIn('CIG announces',text)
        self.assertIn('so it may be on now',self.ask('is the iae on now',date(2026,11,20)))
        self.assertIn('no fixed season',self.ask('is xenothreat on right now'))
        listed=self.ask('what events are coming up');self.assertIn('Luminalia',listed);self.assertIn('Red Festival usually',listed);self.assertNotIn('Coramor is',self.ask('what events are coming up',date(2026,8,1)))
        self.assertIn('1 Luminalia contract: Luminalia Gift Run',self.ask('any luminalia missions'));self.assertNotIn('Haul',self.ask('any luminalia missions'))

    def test_saved_dates_win_and_expire(self):
        self.assertIn('Saved: Invictus Launch Week',ev.command(self.kb,'/event-set',['fleet week','2027-05-20','2027-06-01','Area18']))
        self.assertIn('runs May 20 to June 1, starting in 5 days',self.ask('when is invictus',date(2027,5,15)))
        self.assertIn('is on until June 1',self.ask('is invictus on',date(2027,5,31)))
        self.assertIn('2028',self.ask('when is invictus',date(2027,6,5)))
        self.assertEqual([e['name'] for e in ev.upcoming(self.kb,date(2027,5,25),0)],['Invictus Launch Week'])
        for bad in (['x','2027-05-20'],['x','May 20','2027-06-01'],['x','2027-06-01','2027-05-20'],['x','2027-01-01','2027-12-31']):
            with self.assertRaises(ValueError):ev.command(self.kb,'/event-set',bad)
        self.assertIn('Removed',ev.command(self.kb,'/event-remove',['Invictus Launch Week']));self.assertIn('no saved dates',ev.command(self.kb,'/event-remove',['Invictus Launch Week']))

    def test_launch_line_once_per_event(self):
        self.assertIn('Luminalia is December 22, tomorrow',ev.notice(self.kb,XMAS,mark=False));self.assertIn('Luminalia',ev.notice(self.kb,XMAS));self.assertEqual(ev.notice(self.kb,date(2026,12,22)),'')
        self.assertIn('Luminalia',ev.notice(self.kb,date(2027,12,20)));self.assertEqual(ev.notice(self.kb,date(2026,8,2)),'')


if __name__=='__main__':unittest.main()
