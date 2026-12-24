"""A real-format injury line from the log to the spoken warning, the answer and the body display (owner request 2026-12-24)."""
import os
import tempfile
import time
import unittest
from datetime import datetime,timezone
from pathlib import Path

from sc_copilot import game_log
from sc_copilot.body_ask import latest,parse,reply
from sc_copilot.live_displays import view
from sc_copilot.reactions import Reactor


def stamped(rest):
    return '<'+datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')+'> [Notice] '+rest+'\n'


def notice(text):
    return stamped(f'<SHUDEvent_OnNotification> Added notification "{text} : " [91] to queue. New queue size: 1 [Team_Test]')


class InjuryTest(unittest.TestCase):
    def test_sample_log_line_is_spoken_answered_and_shown(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'Game.log';path.write_text('start\n')
            reader=game_log.Reader(path);self.assertEqual(reader.poll(),[])
            with path.open('a') as stream:stream.write(notice('Moderate Injury Detected - Right Arm - Tier 2 Treatment Required'))
            event,=reader.poll()
            self.assertEqual((event.kind,event.name,event.amount,event.extra),('injury','right arm',2,'moderate'))
            reactor=Reactor();reactor.event(event,time.monotonic())
            self.assertTrue(reactor.waiting[0].fact.startswith('Your right arm has a moderate injury. You need a tier 2 medical bed'))
            hurts=[(event.name,event.extra,event.amount,0.0)]
            self.assertIn('Your right arm has a moderate injury',reply(parse('which body part is hurt'),{},False,hurts,30.0))
            shown=view('Receiving frames',{},True,injuries=[h[:3] for h in latest(hurts)]).conditions
            self.assertEqual([(c.label,c.detail,c.severity,c.area) for c in shown],[('Right arm','Tier 2 med bed','serious','right arm')])
            with path.open('a') as stream:stream.write(stamped('<MED BED HEAL> surgery event Success head: false rightArm: true'))
            healed,=reader.poll();self.assertEqual((healed.kind,healed.name),('healed','right arm'))

    def test_the_channel_being_played_is_read(self):
        with tempfile.TemporaryDirectory() as folder:
            live=Path(folder)/'LIVE';ptu=Path(folder)/'PTU'
            for channel,written in ((live,1000),(ptu,2000)):
                channel.mkdir();(channel/'Game.log').write_text('x');os.utime(channel/'Game.log',(written,written))
            (live/'Data.p4k').write_bytes(b'x')
            from unittest.mock import patch
            with patch('sc_copilot.starstrings.resolve_game_dir',return_value=(live,'chosen')):
                self.assertEqual(game_log.locate(folder),ptu/'Game.log')


if __name__=='__main__':unittest.main()
