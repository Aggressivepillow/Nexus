"""Executive hangar and keycard timers, server status and the shard line."""
import importlib.util
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sc_copilot import verse_tools as v
from sc_copilot.copilot_voice import wake_command
from test_crew_members import WindowBase

NOW=1_900_000_000.0
def config(start='2030-03-17T17:46:40Z',opened=3900000,closed=7200000):
    return json.dumps({'serverStartTimes':{'initialOpenTime':start,'openDurationMs':opened,'closeDurationMs':closed}}).encode()
def feed(*titles):
    return ('<rss><channel>'+''.join(f'<item><title>{t}</title></item>' for t in titles)+'</channel></rss>').encode()


class RuleTests(unittest.TestCase):
    def test_whole_sentences_only(self):
        for text,want in (('Is the executive hangar open?','hangar'),('Nexus, when does the exec hangar open next','hangar'),('executive hangar timer','hangar'),
                          ('the executive hangar just opened','saw-open'),('exec hangar has just closed','saw-closed'),('start a keycard timer','blue'),
                          ('set a comp board timer','comp'),('start the red keycard timer','red'),('are the servers up?','status'),('server status','status'),
                          ('what server am I on?','shard'),("what's my shard",'shard')):self.assertEqual(v.parse(text),want,text)
        for text in ('how do I open an executive hangar','what are executive hangars','is the hangar open','open the hangar','set a timer for 5 minutes','/server status',None):
            self.assertIsNone(v.parse(text),text)

    def test_saving_ones_need_certain_speech(self):
        self.assertEqual(wake_command('is the executive hangar open',('low confidence',)),'verse')
        for text in ('the executive hangar just opened','start a keycard timer','back up my controls'):
            self.assertEqual(wake_command(text),'verse');self.assertIsNone(wake_command(text,('low confidence',)),text)


class HangarTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.path=Path(tmp.name)/'hangar_timer.json'

    def test_phases_and_lights(self):
        cycle={'start':0.0,'open':3900.0,'closed':7200.0}
        self.assertEqual(v.phase(cycle,0),(True,3900.0,5));self.assertEqual(v.phase(cycle,13*60),(True,52*60,4))
        self.assertEqual(v.phase(cycle,62*60)[2],0);self.assertEqual(v.phase(cycle,65*60),(False,7200.0,0))
        self.assertEqual(v.phase(cycle,65*60+97*60),(False,23*60,4));self.assertEqual(v.phase(cycle,11100),(True,3900.0,5))

    def test_tracker_is_asked_once_and_private_mode_stays_offline(self):
        asked=[]
        def get(url,limit):asked.append(url);return config()
        self.assertIn('do not have',v.hangar(self.path,NOW,private=True,get=get));self.assertEqual(asked,[])
        self.assertIn('open for about another',v.hangar(self.path,NOW+60,get=get))
        v.hangar(self.path,NOW+600,get=get);self.assertEqual(asked,[v.HANGAR_URL])

    def test_a_failed_fetch_and_what_you_saw(self):
        def down(url,limit):raise OSError
        self.assertIn('could not get',v.hangar(self.path,NOW,get=down))
        self.assertIn('open now',v.saw(self.path,'saw-open',NOW))
        said=v.hangar(self.path,NOW+3900+60,get=down);self.assertIn('closed',said);self.assertIn('when you saw it',said)
        # A tracker start newer than the sighting (a server restart) takes over.
        later=NOW+86400
        with patch.object(v,'REFRESH',0):said=v.hangar(self.path,later,get=lambda u,l:config('2030-03-18T17:46:40Z'))
        self.assertIn('community tracker',said)

    def test_bad_tracker_files_are_refused(self):
        for raw in (b'{}',b'nope',config('soon'),config(opened=-1),config(closed=True),config('1999-01-01T00:00:00Z'),config('2030-03-17T17:46:40')):
            with self.assertRaises(ValueError,msg=raw):v.shared_cycle(raw,NOW)

    def test_only_the_two_addresses(self):
        with self.assertRaises(ValueError):v.fetch('https://example.com/',10)


class StatusAndShardTests(unittest.TestCase):
    def test_status_feed(self):
        self.assertEqual(v.status_line(feed('[Resolved] Live Deployment')),'RSI lists no open incident or maintenance.')
        self.assertIn('Login problems',v.status_line(feed('Login problems','[Resolved] Old')))
        self.assertIn('Private',v.status(private=True,get=lambda *a:self.fail('went online')))
        for raw in (b'<html>',b'<rss><channel/></rss>',b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>'):self.assertIn('could not read',v.status(get=lambda u,l:raw))

    def test_newest_join_line_wins_even_across_blocks(self):
        line=b'<2030-01-01T00:00:00.000Z> [Notice] <Join PU> address[192.0.2.7] port[64300] shard[%s] locationId[1]\n'
        with tempfile.TemporaryDirectory() as tmp:
            log=Path(tmp)/'Game.log';log.write_bytes(line%b'pub_euw1b_111_020'+b'x\n'*500+line%b'pub_use1b_11218564_130'+b'y\n'*900)
            for block in (64,500,1<<20):self.assertEqual(v.last_shard(log,block=block),'pub_use1b_11218564_130')
            log.write_bytes(b'nothing\n');self.assertEqual(v.last_shard(log),'')
        said=v.shard_line('pub_use1b_11218564_130');self.assertIn('US East',said);self.assertIn('number 130',said);self.assertNotIn('192.0',said)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'needs PySide6')
class WindowTests(WindowBase):
    def test_timer_and_status_by_voice_and_typed(self):
        self.assertEqual(self.hear('start a keycard timer')[0],'15 minute timer started.')
        self.assertEqual([r.kind for r in self.w.timed_reminders.items],['timer'])
        with patch.object(v,'fetch',lambda url,limit:feed('[Resolved] x')):
            self.w.question.setText('are the servers up?');self.w.ask()
            end=time.monotonic()+20
            while self.w.verse.worker is not None and time.monotonic()<end:self.app.processEvents();time.sleep(.01)
        self.assertIsNone(self.w.verse.worker);self.assertIn('no open incident',self.w.output.toPlainText());self.assertEqual(self.sent,[])


if __name__=='__main__':unittest.main()
