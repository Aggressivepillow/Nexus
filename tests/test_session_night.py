"""Nightly session summaries, player-reported contracts and the questions about tonight (session_log, copilot_voice)."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from datetime import datetime
from sc_copilot import eastern
from sc_copilot import session_log as sl
from sc_copilot.copilot_voice import route
from sc_copilot.session_memory import SessionMemory


def at(day,hour,minute=0):
    """Eastern wall-clock seconds for 2026-12-<day> hour:minute."""
    return eastern.epoch(datetime(2026,12,day,hour,minute))


def session(day,hour,played=3600,earned=0,spent=0,contracts=(),reported=(),balance=True):
    return sl.Session(at(day,hour),at(day,hour)+played,played,1000 if balance else None,1000+earned-spent if balance else None,earned,spent,
                      [{'title':t,'payout':p} for t,p in contracts],[{'title':t,'payout':p} for t,p in reported])


class NightTests(unittest.TestCase):
    def test_after_midnight_counts_to_the_evening_before(self):
        self.assertEqual(sl.night_of(at(20,23)),'2026-12-20')
        self.assertEqual(sl.night_of(at(21,2)),'2026-12-20')
        self.assertEqual(sl.night_of(at(21,sl.NIGHT_START)),'2026-12-21')

    def test_night_report_combines_sessions_and_keeps_reported_apart(self):
        found=[session(20,20,3600,50_000,10_000,[('Deliver boxes',20_000)]),
               session(21,1,1800,30_000,0,[('Bounty: Vlk',30_000)],[('salvage job',40_000)])]
        text=sl.night_report(found,'2026-12-20')
        self.assertIn('2 sessions, 1 h 30 min played',text)
        self.assertIn('Earned 80,000 aUEC, spent 10,000 aUEC, net +70,000 aUEC',text)
        self.assertIn('Contracts finished: 2, 50,000 aUEC paid on screen',text)
        self.assertIn('Best payout: Bounty: Vlk (30,000 aUEC)',text)
        self.assertIn('You said you finished: 1, 40,000 aUEC by your count (your word',text)
        spoken=sl.night_spoken(found)
        self.assertEqual(spoken,'Tonight you played 1 hour 30 minutes, earned 80,000 and spent 10,000 aUEC, net plus 70,000. '
                                '3 contracts finished, counting the ones you told me about.')

    def test_answers_about_tonight(self):
        found=[session(20,20,5400,20_000,5_000,[('Deliver boxes',20_000)],[('bounty',None)])]
        self.assertEqual(sl.answer('played',found),"You've played 1 hour 30 minutes tonight.")
        self.assertEqual(sl.answer('earned',found),"Tonight you've earned 20,000 and spent 5,000 aUEC, net plus 15,000.")
        self.assertEqual(sl.answer('contracts',found),'Tonight, 1 seen finished: Deliver boxes; 1 you told me about: bounty.')
        self.assertIn('Nothing logged tonight',sl.answer('earned',[]))
        self.assertIn("hasn't reported your balance",sl.answer('earned',[session(20,20,balance=False)]))

    def test_last_night_once_and_not_tonight(self):
        sessions=[session(19,21),session(20,22,earned=5_000)]
        key,text=sl.last_night(sessions,now=at(21,12))
        self.assertEqual(key,'2026-12-20');self.assertIn('Night of 2026-12-20',text)
        self.assertIsNone(sl.last_night(sessions,now=at(21,12),shown='2026-12-20'))
        self.assertEqual(sl.last_night(sessions,now=at(21,2))[0],'2026-12-19')   # 2 AM: the 20th is still tonight
        self.assertIsNone(sl.last_night([],now=at(21,12)))

    def test_week_lists_nights_newest_first(self):
        text=sl.week([session(18,20,earned=1_000),session(20,21,contracts=[('A',5)])],now=at(21,12))
        lines=text.splitlines()
        self.assertEqual(lines[0],'Last 7 nights (newest first):')
        self.assertIn('2026-12-20',lines[1]);self.assertIn('2026-12-18',lines[2])
        self.assertIn('Total: 2 h 00 min played',lines[-1])
        self.assertEqual(sl.week([],now=at(21,12)),'No sessions logged in the last 7 nights.')


class ReportedTests(unittest.TestCase):
    def test_reported_contract_starts_a_session_and_is_saved(self):
        t=sl.Tracker(clock=lambda:at(20,21))
        self.assertTrue(t.report('bounty contract',25_000))
        t.report('x'*200,-5)
        s=t.current()
        self.assertEqual(s.reported,[{'title':'bounty contract','payout':25_000},{'title':'x'*sl.MAX_TITLE,'payout':None}])
        self.assertEqual((s.earned,s.contracts),(0,[]))   # the player's word never changes the wallet totals
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'log.json'
            self.assertEqual(sl.record(t.end(),path=path),'Session saved to the session log.')
            self.assertEqual(sl.load(path)[0].reported[0],{'title':'bounty contract','payout':25_000})
            self.assertEqual(sl.record([s],private=True,path=path),'Session not saved (private mode).')

    def test_reported_limit(self):
        t=sl.Tracker()
        for _ in range(sl.MAX_REPORTED):self.assertTrue(t.report('job'))
        self.assertFalse(t.report('job'))

    def test_old_logs_without_reported_still_load_and_bad_entries_are_rejected(self):
        raw=session(20,20).to_dict();del raw['reported']
        self.assertEqual(sl.Session.from_dict(raw).reported,[])
        for bad in ([{'title':'a','payout':0}],[{'title':5,'payout':None}],'x',[{'title':'a','payout':True}]):
            self.assertIsNone(sl.Session.from_dict({**raw,'reported':bad}))

    def test_shown_marker_survives_saves_and_bad_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'log.json'
            self.assertEqual(sl.shown(path),'')
            sl.mark_shown('2026-12-20',path=path);self.assertEqual(sl.shown(path),'2026-12-20')
            sl.record([session(21,20)],path=path);self.assertEqual(sl.shown(path),'2026-12-20')
            sl.mark_shown('2026-12-21',private=True,path=path);self.assertEqual(sl.shown(path),'2026-12-20')
            sl.mark_shown('../x',path=path);self.assertEqual(sl.shown(path),'2026-12-20')
            data=json.loads(path.read_text());data['shown']='nonsense';path.write_text(json.dumps(data))
            self.assertEqual(sl.shown(path),'')

    def test_night_commands(self):
        t=sl.Tracker();t.report('bounty',10_000)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'log.json'
            typed,spoken=sl.command('/session-night',t,path=path)
            self.assertIn('(so far): 1 session',typed);self.assertIn('1 contract finished',spoken)
            self.assertIn('Last 7 nights',sl.command('/session-week',t,path=path)[0])
            self.assertIn('/session-night',sl.command('/session-night extra',t,path=path)[0])


class PhraseTests(unittest.TestCase):
    def test_player_says_they_finished_a_contract(self):
        m=SessionMemory()
        cases={'I just finished the bounty contract for 25k':('bounty contract',25_000),
               'I finished a delivery mission, paid 12,500':('delivery mission',12_500),
               'Nexus, I turned in the salvage job and got paid 40 thousand':('salvage job',40_000),
               "I've completed the mission":('mission',None)}
        for text,expected in cases.items():self.assertEqual(m.note(text),('finished',expected),text)
        self.assertIsNone(m.note('I finished my drink'))
        self.assertIsNone(m.note('I finished the bounty, what next?'))
        self.assertEqual(m.note('I finished the bounty',private=True)[0],'note')

    def test_questions_about_tonight_route_to_the_night_log(self):
        cases={'nightly summary':'night','How is my night going?':'night','How much have I made tonight?':'earned',
               'how much money have I earned':'earned','how long have I been playing':'played',
               'How many contracts have I finished tonight?':'contracts','what missions did I complete today':'contracts'}
        for text,kind in cases.items():self.assertEqual(route(text),('night',kind),text)
        self.assertEqual(route('what did I earn today'),('recap',None))   # unchanged: this session's recap
        self.assertIsNone(route('nightly summary of the patch'))


if __name__=='__main__':unittest.main()
