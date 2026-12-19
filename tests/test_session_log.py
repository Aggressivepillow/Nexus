import json
import tempfile
import unittest
from pathlib import Path

from sc_copilot import session_log as sl


def tracker(start=1_700_000_000.0):
    clock=iter(range(10**6))
    return sl.Tracker(clock=lambda:start+next(clock))


class TrackerTests(unittest.TestCase):
    def test_time_played_skips_long_gaps(self):
        t=tracker()
        for stamp in (0,10,20,30):t.update({},stamp)
        t.update({},30+sl.GAP+1)        # loading screen: not counted
        t.update({},30+sl.GAP+11)
        self.assertAlmostEqual(t.current().played,40.0)

    def test_earned_spent_and_zero_balance_ignored(self):
        t=tracker()
        for stamp,balance in ((0,10_000),(1,0),(2,15_000),(3,12_000),(4,20_000)):
            t.update({'actor_uec_balance':balance},stamp)
        s=t.current()
        self.assertEqual((s.start_balance,s.end_balance,s.earned,s.spent,s.net),(10_000,20_000,13_000,3_000,10_000))

    def test_bad_values_and_old_stamps_ignored(self):
        t=tracker()
        t.update({'actor_uec_balance':500},5)
        for stamp,values in ((4,{'actor_uec_balance':9}),(float('nan'),{}),(6,{'actor_uec_balance':-5}),(7,{'actor_uec_balance':True}),(8,'x')):
            t.update(values,stamp)
        s=t.current();self.assertEqual((s.earned,s.spent,s.end_balance),(0,0,500))

    def test_contract_finished_by_objectives_then_paid(self):
        t=tracker();c={'contract_id':'c1','contract_title':'Deliver boxes','contract_total':2}
        t.update({**c,'contract_done':1,'actor_uec_balance':1000},0)
        t.update({'actor_uec_balance':1000},1)    # revision change: details briefly missing
        t.update({**c,'contract_done':2,'actor_uec_balance':1000},2)
        t.update({**c,'contract_done':2,'actor_uec_balance':1000},3)
        t.update({'actor_uec_balance':1000},4)    # tracking stops
        t.update({'actor_uec_balance':26_000},10)
        self.assertEqual(t.current().contracts,[{'title':'Deliver boxes','payout':25_000}])

    def test_contract_counted_when_untracked_and_paid_soon(self):
        t=tracker()
        t.update({'contract_title':'Bounty','actor_uec_balance':100},0)
        t.update({'actor_uec_balance':100},1)
        t.update({'actor_uec_balance':5100},20)
        self.assertEqual(t.current().contracts,[{'title':'Bounty','payout':5000}])

    def test_abandoned_or_late_payment_not_counted(self):
        t=tracker()
        t.update({'contract_title':'Patrol','actor_uec_balance':100},0)
        t.update({'actor_uec_balance':100},1)
        t.update({'actor_uec_balance':200},1+sl.PAYOUT_WINDOW+5)
        s=t.current();self.assertEqual(s.contracts,[]);self.assertEqual(s.earned,100)

    def test_same_contract_back_after_revision_is_not_finished(self):
        t=tracker();c={'contract_id':'x','contract_title':'Salvage','contract_done':0,'contract_total':3}
        t.update({**c,'actor_uec_balance':100},0);t.update({'actor_uec_balance':100},1)
        t.update({**c,'actor_uec_balance':100},2);t.update({**c,'actor_uec_balance':400},3)   # trade sale while still tracked
        self.assertEqual(t.current().contracts,[])

    def test_reopened_objectives_remove_unpaid_finish(self):
        t=tracker();c={'contract_id':'x','contract_title':'Hauling','contract_total':2}
        t.update({**c,'contract_done':2},0);self.assertEqual(len(t.current().contracts),1)
        t.update({**c,'contract_done':1},1);self.assertEqual(t.current().contracts,[])

    def test_logoff_check_and_long_gap_end_session(self):
        t=tracker()
        t.update({'actor_uec_balance':100},0);t.update({'actor_uec_balance':300},sl.MIN_PLAY+1)
        self.assertEqual(t.check(sl.MIN_PLAY+2),[])
        ended=t.check(sl.MIN_PLAY+2+sl.LOGOFF_AFTER);self.assertEqual(len(ended),1);self.assertEqual(ended[0].earned,200)
        self.assertIsNone(t.current());self.assertEqual(t.check(10**6),[])
        t.update({'actor_uec_balance':50},1000);t.update({'actor_uec_balance':80},1001)
        t.update({'actor_uec_balance':80},1001+sl.LOGOFF_AFTER+1)   # frames resume after a log-off nobody checked
        self.assertEqual([s.earned for s in t.check(1002+sl.LOGOFF_AFTER)],[30])
        self.assertEqual(t.current().start_balance,80)

    def test_trivial_session_not_kept(self):
        t=tracker();t.update({},0);t.update({},5)
        self.assertEqual(t.end(),[]);self.assertIsNone(t.current())


class TextTests(unittest.TestCase):
    def test_report_and_spoken(self):
        s=sl.Session(1_700_000_000.0,1_700_007_000.0,6300.0,10_000,110_000,120_000,20_000,[{'title':'A','payout':50_000},{'title':'B','payout':0}])
        text=sl.report(s)
        self.assertIn('1 h 45 min played',text);self.assertIn('Earned 120,000 aUEC, spent 20,000 aUEC, net +100,000 aUEC',text)
        self.assertIn('Contracts finished: 2, 50,000 aUEC paid on screen',text);self.assertIn('  - A (50,000 aUEC)',text)
        self.assertIn('about 57,142 aUEC per hour',text)
        self.assertEqual(sl.spoken(s),'Session recap. You played 1 hour 45 minutes, earned 120,000 and spent 20,000 aUEC, net plus 100,000. 2 contracts finished.')
        loss=sl.Session(0.0,0.0,59.0,100,50,0,50)
        self.assertIn('net minus 50',sl.spoken(loss));self.assertIn('0 minutes',sl.spoken(loss))
        self.assertIn('balance was not reported',sl.spoken(sl.Session(0.0)))
        self.assertIn('none seen',sl.report(sl.Session(0.0),True))

    def test_titles_are_cleaned(self):
        self.assertEqual(sl.title_text('  Bad\x00\n title '+'x'*200)[:10],'Bad title ')
        self.assertEqual(len(sl.title_text('y'*500)),sl.MAX_TITLE);self.assertEqual(sl.title_text(5),'')


class StorageTests(unittest.TestCase):
    def test_round_trip_bounds_and_history(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'log.json'
            self.assertEqual(sl.load(path),[]);self.assertIn('empty',sl.history([]))
            sessions=[sl.Session(1_700_000_000.0+i,1_700_000_100.0+i,600.0,100,100+i,i,0,[{'title':'T','payout':i}]) for i in range(sl.MAX_SESSIONS+5)]
            self.assertEqual(sl.record(sessions[:3],path=path),'Session saved to the session log.')
            sl.record(sessions[3:],path=path)
            loaded=sl.load(path);self.assertEqual(len(loaded),sl.MAX_SESSIONS);self.assertEqual(loaded[-1].earned,sl.MAX_SESSIONS+4)
            self.assertIn(f'Last 10 of {sl.MAX_SESSIONS} saved sessions',sl.history(loaded))
            self.assertEqual(sl.record(sessions[:1],private=True,path=path),'Session not saved (private mode).')

    def test_malformed_files_are_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'log.json'
            good=sl.Session(1.0,2.0,60.0).to_dict()
            for body in ('{bad',json.dumps({'format':'other','sessions':[]}),json.dumps([1]),'x'*(sl.MAX_FILE+1)):
                path.write_text(body,encoding='utf-8');self.assertEqual(sl.load(path),[])
            bad=[{**good,'earned':-1},{**good,'played':'1'},{**good,'contracts':[{'title':1,'payout':0}]},{**good,'start_balance':1.5},'x',
                 {**good,'contracts':[{'title':'t','payout':0}]*(sl.MAX_CONTRACTS+1)}]
            path.write_text(json.dumps({'format':sl.FORMAT,'sessions':[good,*bad]}),encoding='utf-8')
            self.assertEqual(len(sl.load(path)),1)


class CommandTests(unittest.TestCase):
    def test_commands(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'log.json';t=tracker()
            self.assertIsNone(sl.command('/session-new',t,path=path));self.assertIsNone(sl.command('hello',t,path=path))
            self.assertEqual(sl.command('/session now',t,path=path)[0],sl.HELP)
            self.assertIn('No session in progress',sl.command('/session',t,path=path)[0])
            self.assertIn('No session to end',sl.command('/session-end',t,path=path)[0])
            t.update({'actor_uec_balance':100},0);t.update({'actor_uec_balance':900},1)
            self.assertIn('Session in progress since',sl.command('/SESSION',t,path=path)[0])
            text,voice=sl.command('/session-end',t,path=path)
            self.assertIn('Earned 800 aUEC',text);self.assertIn('Session saved',text);self.assertTrue(voice.startswith('Session recap.'))
            self.assertIn('1 saved sessions',sl.command('/session-log',t,path=path)[0])
            self.assertIn('unchanged',sl.command('/session-log-clear',t,private=True,path=path)[0])
            self.assertIn('cleared',sl.command('/session-log-clear',t,path=path)[0]);self.assertEqual(sl.load(path),[])


class LiveStateTests(unittest.TestCase):
    def test_live_state_feeds_shared_tracker(self):
        from sc_copilot.live_telemetry import LiveState
        t=tracker()
        LiveState(session=t).update({'actor_uec_balance':100},0.0)
        LiveState(session=t).update({'actor_uec_balance':150},1.0)   # reconnect: new LiveState, same session
        self.assertEqual(t.current().earned,50)
        LiveState().update({'actor_uec_balance':1},2.0)


if __name__=='__main__':
    unittest.main()
