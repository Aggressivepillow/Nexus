"""Music control: which sentences count, the reply, and the real script on Windows."""
import importlib.util
import json
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from sc_copilot import music
from sc_copilot.copilot_voice import wake_command
from test_crew_members import WindowBase


class RuleTests(unittest.TestCase):
    def test_whole_sentences_about_the_music(self):
        for text,want in (('Pause the music.','pause'),('stop the music','pause'),('Nexus, please play some music','play'),('resume Spotify','play'),('Next song, please!','next'),('skip this track','next'),
                          ('previous song','previous'),('go back a song','previous'),('What song is this?','playing'),("what's playing right now?",'playing')):self.assertEqual(music.parse(text),want,text)
        for text in ('stop','next','I like this song','play the next mission','skip the cutscene','what is this','pause','stop the ship','/music',None,'x'*200):self.assertIsNone(music.parse(text),text)

    def test_heard_with_an_open_microphone_but_not_when_uncertain(self):
        self.assertEqual(wake_command('next song'),'music');self.assertIsNone(wake_command('next song',('low confidence',)))

    def test_replies(self):
        on={'session':True,'done':True,'status':'Playing'}
        self.assertEqual(music.reply('next',on),'Next song.');self.assertIn('refused',music.reply('next',{**on,'done':False}));self.assertIn("don't see",music.reply('play',{'session':False}));self.assertIn('Windows',music.reply('play',{}))
        self.assertEqual(music.reply('playing',{**on,'title':'Fly\x00 Me\n','artist':'Ada'}),'Fly Me, by Ada.');self.assertEqual(music.reply('playing',{**on,'title':'Fly','status':'Paused'}),'Fly, but it is paused.')
        self.assertIn("doesn't say",music.reply('playing',on));self.assertLess(len(music.reply('playing',{**on,'title':'x'*9999})),110)

    def test_only_a_well_formed_result_counts(self):
        self.assertEqual(music.result(b'\xef\xbb\xbf{"session":false}\r\n'),{'session':False})
        for raw in (b'',b'nope',b'[]',b'{"session":"yes"}',b'\xff\xfe'):self.assertEqual(music.result(raw),{},raw)

    @unittest.skipUnless(sys.platform=='win32','n/a on this platform: Windows media controls')
    def test_the_script_runs_on_windows(self):
        program,arguments=music.command();done=subprocess.run([program,*arguments],input=b'playing',capture_output=True,timeout=60)
        self.assertEqual(done.returncode,0,done.stderr[-2000:]);self.assertIn('session',music.result(done.stdout))


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'needs PySide6')
class WindowTests(WindowBase):
    def run_as(self,text,output,typed=False,code=0):
        script=f'import sys;kind=sys.stdin.read();print({output!r});sys.exit({code})'
        with patch.object(music,'command',lambda:(sys.executable,['-c',script])):
            self.spoken.clear()
            if typed:self.w.question.setText(text);self.w.ask()
            else:self.w.submit_background_voice(text,origin='wake')
            end=time.monotonic()+20
            while self.w.music.process is not None and time.monotonic()<end:self.app.processEvents();time.sleep(.01)
        self.assertIsNone(self.w.music.process);return self.spoken[0][0] if self.spoken else None

    def test_said_and_typed(self):
        self.assertEqual(self.run_as('next song',json.dumps({'session':True,'done':True})),'Next song.');self.assertEqual(self.sent,[])
        self.run_as('what song is this?',json.dumps({'session':True,'title':'Fly','status':'Playing'}),typed=True);self.assertIn('Fly.',self.w.output.toPlainText());self.assertEqual(self.w.question.text(),'')

    def test_a_failure_is_said(self):
        self.assertIn('did not let me',self.run_as('next song','{}',code=1))
        with patch.object(music,'command',lambda:('/no/such/program',[])):self.w.submit_background_voice('next song',origin='wake')
        end=time.monotonic()+5
        while self.w.music.process is not None and time.monotonic()<end:self.app.processEvents()
        self.assertIsNone(self.w.music.process);self.assertIn('did not let me',self.spoken[-1][0])


if __name__=='__main__':unittest.main()
