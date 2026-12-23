"""Voice paths that previously needed a person: microphone errors, device listing, the Windows speech
engine command line and the real System.Speech scripts (Windows only), and the Piper playback adapter."""
import base64, importlib.util, io, json, os, shutil, subprocess, sys, tempfile, unittest, wave
from pathlib import Path
from unittest.mock import Mock, patch

from sc_copilot import voice
from sc_copilot.voice import (Recorder, devices, speech_command, speech_request, wake_command, wake_request,
                              SPEAK_SCRIPT, WAKE_SCRIPT, MAX_BYTES, RATE)


def fake_sounddevice():
    lib=Mock(); lib.query_devices.return_value=[
        {'name':'Speakers','max_input_channels':0},{'name':'Headset mic','max_input_channels':1},{'name':'Array','max_input_channels':2}]
    return lib


class RecorderTests(unittest.TestCase):
    def test_overflow_is_reported_once_and_state_resets(self):
        lib=fake_sounddevice()
        with patch.dict('sys.modules',{'sounddevice':lib}):
            r=Recorder(); r.start(device=1)
            self.assertEqual(lib.RawInputStream.call_args.kwargs['device'],1)
            self.assertEqual(lib.RawInputStream.call_args.kwargs['samplerate'],RATE)
            callback=lib.RawInputStream.call_args.kwargs['callback']
            callback(b'\1\0'*10,10,None,Mock(input_overflow=True))
            with self.assertRaisesRegex(RuntimeError,'overflow'): r.stop()
            self.assertIsNone(r.stream); self.assertFalse(r.overflow); self.assertEqual(len(r.audio),0)
            r.start(); callback=lib.RawInputStream.call_args.kwargs['callback']
            callback(b'\1\0'*10,10,None,Mock(input_overflow=False))
            self.assertEqual(r.stop(),b'\1\0'*10)

    def test_double_start_refused_without_opening_second_stream(self):
        lib=fake_sounddevice()
        with patch.dict('sys.modules',{'sounddevice':lib}):
            r=Recorder(); r.start()
            with self.assertRaisesRegex(RuntimeError,'already active'): r.start()
            self.assertEqual(lib.RawInputStream.call_count,1); r.stop()

    def test_failed_start_closes_stream_and_keeps_recorder_idle(self):
        lib=fake_sounddevice(); stream=lib.RawInputStream.return_value; stream.start.side_effect=OSError('busy')
        with patch.dict('sys.modules',{'sounddevice':lib}):
            r=Recorder()
            with self.assertRaises(OSError): r.start()
            stream.close.assert_called_once(); self.assertIsNone(r.stream); self.assertEqual(r.stop(),b'')

    def test_stream_close_runs_even_if_stop_fails(self):
        lib=fake_sounddevice(); stream=lib.RawInputStream.return_value; stream.stop.side_effect=OSError('gone')
        with patch.dict('sys.modules',{'sounddevice':lib}):
            r=Recorder(); r.start()
            with self.assertRaises(OSError): r.stop()
            stream.close.assert_called_once(); self.assertIsNone(r.stream)

    def test_devices_lists_inputs_only(self):
        with patch.dict('sys.modules',{'sounddevice':fake_sounddevice()}):
            self.assertEqual(devices(),[(1,'Headset mic'),(2,'Array')])


class SoundDevices(unittest.TestCase):
    def setUp(self):
        self.lib=fake_sounddevice();self.addCleanup(voice.OPEN.clear)
        p=patch.dict('sys.modules',{'sounddevice':self.lib});p.start();self.addCleanup(p.stop)

    def host(self,name):
        self.lib.query_devices.return_value={'hostapi':2};self.lib.query_hostapis.return_value={'name':name}

    def test_wasapi_devices_may_convert_the_rate(self):
        self.host('Windows WASAPI');r=Recorder();r.start(7);r.stop()
        self.lib.WasapiSettings.assert_called_once_with(auto_convert=True)
        self.assertIs(self.lib.RawInputStream.call_args.kwargs['extra_settings'],self.lib.WasapiSettings.return_value)

    def test_other_devices_and_the_default_get_no_extra_settings(self):
        self.host('MME')
        for device in (7,None):
            r=Recorder();r.start(device);r.stop();self.assertNotIn('extra_settings',self.lib.RawInputStream.call_args.kwargs)

    def test_the_device_list_is_read_again_only_without_an_open_stream(self):
        r=Recorder();r.start();self.assertFalse(voice.rescan());self.lib._terminate.assert_not_called()
        r.stop();self.assertTrue(voice.rescan());self.lib._terminate.assert_called_once();self.lib._initialize.assert_called_once()

    def test_a_stream_that_failed_to_start_or_stop_does_not_block_it(self):
        stream=self.lib.RawInputStream.return_value;stream.start.side_effect=OSError('busy')
        with self.assertRaises(OSError):Recorder().start()
        stream.start.side_effect=None;stream.stop.side_effect=OSError('gone');r=Recorder();r.start()
        with self.assertRaises(OSError):r.stop()
        self.assertTrue(voice.rescan())


class SpeechCommandTests(unittest.TestCase):
    def test_non_windows_refuses(self):
        with patch.object(sys,'platform','linux'):
            with self.assertRaises(RuntimeError): speech_command()
            with self.assertRaises(RuntimeError): wake_command()

    def test_windows_command_is_fixed_powershell_with_static_script(self):
        with patch.object(sys,'platform','win32'), patch.dict(os.environ,{'SystemRoot':r'C:\Windows'}):
            exe,args=speech_command(); wexe,wargs=wake_command()
        self.assertTrue(exe.endswith('powershell.exe')); self.assertIn('System32',exe); self.assertEqual(exe,wexe)
        self.assertEqual(args[:4],['-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand']); self.assertEqual(wargs[:4],args[:4])
        self.assertEqual(base64.b64decode(args[-1]).decode('utf-16-le'),SPEAK_SCRIPT)
        self.assertEqual(base64.b64decode(wargs[-1]).decode('utf-16-le'),WAKE_SCRIPT)

    def test_hostile_text_stays_data(self):
        payload=speech_request('"; Remove-Item C:\\ -Recurse #\u00e9'*500,'v',3,50)
        self.assertTrue(payload.isascii())
        data=json.loads(payload); self.assertEqual(len(data['text']),4000); self.assertNotIn(data['text'],SPEAK_SCRIPT)
        for bad in ((11,50),(-11,50),(0,101),(0,-1)):
            with self.assertRaises(ValueError): speech_request('x',rate=bad[0],volume=bad[1])


POWERSHELL=shutil.which('powershell') if sys.platform=='win32' else None


@unittest.skipUnless(sys.platform=='win32','n/a on this platform: Windows speech engine')
class WindowsSpeechEngineTests(unittest.TestCase):
    """Runs the real System.Speech scripts on Windows CI. Output goes to a WAV file, since runners have no speakers."""
    def setUp(self):
        if not POWERSHELL: self.skipTest('Windows PowerShell missing')

    def run_ps(self,script,stdin=b'',timeout=90):
        encoded=base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        return subprocess.run([POWERSHELL,'-NoLogo','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
                              input=stdin,capture_output=True,timeout=timeout)

    def test_speak_script_synthesises_requested_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav=Path(tmp)/'speech.wav'
            script=SPEAK_SCRIPT.replace('$s.SetOutputToDefaultAudioDevice()',"$s.SetOutputToWaveFile('%s')"%str(wav).replace("'","''"))
            self.assertNotEqual(script,SPEAK_SCRIPT)
            done=self.run_ps(script,speech_request('Quantum drive spooled. Landing gear down.',rate=2,volume=60))
            self.assertEqual(done.returncode,0,done.stderr.decode(errors='replace')[-500:])
            with wave.open(str(wav),'rb') as audio:
                self.assertGreater(audio.getnframes()/audio.getframerate(),0.5)

    def test_self_test_render_script_writes_16k_mono_wav(self):
        from sc_copilot.voice import render_command,render_request
        with tempfile.TemporaryDirectory() as tmp:
            wav=Path(tmp)/'render.wav';exe,args=render_command()
            done=subprocess.run([exe,*args],input=render_request('Landing gear down.',wav),capture_output=True,timeout=90)
            self.assertEqual(done.returncode,0,done.stderr.decode(errors='replace')[-500:])
            with wave.open(str(wav),'rb') as audio:
                self.assertEqual((audio.getnchannels(),audio.getsampwidth(),audio.getframerate()),(1,2,16000))
                self.assertGreater(audio.getnframes(),8000)

    def test_unknown_voice_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            script=SPEAK_SCRIPT.replace('$s.SetOutputToDefaultAudioDevice()',"$s.SetOutputToWaveFile('%s')"%(Path(tmp)/'x.wav'))
            done=self.run_ps(script,speech_request('hello',voice='No Such Voice 123'))
            self.assertNotEqual(done.returncode,0)

    def test_wake_script_parses_and_recogniser_grammar_builds(self):
        check="$e=$null;[void][System.Management.Automation.Language.Parser]::ParseInput(@'\n"+WAKE_SCRIPT+"\n'@,[ref]$null,[ref]$e);if($e.Count){exit 3};Add-Type -AssemblyName System.Speech;$g=New-Object System.Speech.Recognition.GrammarBuilder;$g.Append('hey nexus');exit 0"
        done=self.run_ps(check)
        self.assertEqual(done.returncode,0,done.stderr.decode(errors='replace')[-500:])
        self.assertEqual(json.loads(wake_request('hey nexus')),{'phrase':'hey nexus'})


HAS_QT=importlib.util.find_spec('PySide6') is not None


@unittest.skipUnless(HAS_QT,'Qt not installed')
class NeuralPlaybackTests(unittest.TestCase):
    """The Piper adapter's state machine, driven without a real piper.exe or speakers."""
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        from sc_copilot.neural_qt import NeuralPlayback
        self.player=NeuralPlayback(); self.events=[]; self.done=[]
        self.player.status.connect(self.events.append); self.player.completed.connect(self.done.append)
        self.addCleanup(self.player.stop)
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.dir=Path(tmp.name)

    def arm(self,pcm=b'\0\0'*1600,rate=16000):
        """Put the adapter in the state it has after piper.exe was started."""
        self.player.temp=tempfile.TemporaryDirectory(prefix='sc-copilot-voice-'); self.player.path=Path(self.player.temp.name)/'speech.wav'
        if pcm is not None:
            with wave.open(str(self.player.path),'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
        self.player.active=True; self.player.payload=b'text\n'
        return Path(self.player.temp.name)

    def test_rejects_untrusted_engine_and_cleans_up(self):
        script=self.dir/'piper.cmd'; script.write_text('echo'); model=self.dir/'v.onnx'; model.write_bytes(b'x')
        with self.assertRaisesRegex(ValueError,'piper.exe'): self.player.start(str(script),str(model),'hi',80,0,'')
        self.assertFalse(self.player.active); self.assertIsNone(self.player.temp); self.assertEqual(self.done,[])

    def test_missing_voice_config_rejected(self):
        exe=self.dir/'piper.exe'; exe.write_bytes(b'MZ'); model=self.dir/'v.onnx'; model.write_bytes(b'x')
        with self.assertRaisesRegex(ValueError,'onnx.json'): self.player.start(str(exe),str(model),'hi',80,0,'')
        self.assertIsNone(self.player.temp)

    def test_good_wav_starts_playback_and_end_of_media_completes(self):
        from PySide6.QtCore import QProcess
        from PySide6.QtMultimedia import QMediaPlayer
        folder=self.arm()
        with patch.object(self.player.player,'play') as play:
            self.player.finished(0,QProcess.ExitStatus.NormalExit)
        play.assert_called_once(); self.assertIn('Playing local neural voice.',self.events)
        self.player.media_status(QMediaPlayer.MediaStatus.EndOfMedia)
        self.assertEqual(self.done,[True]); self.assertFalse(self.player.active); self.assertFalse(folder.exists())

    def test_held_wav_folder_is_retried_until_released(self):
        from sc_copilot.neural_qt import remove_temp
        class Held:
            calls=0
            def cleanup(self):
                Held.calls+=1
                if Held.calls<3:raise PermissionError('in use')
        self.assertTrue(remove_temp(Held()));self.assertEqual(Held.calls,3)
        class Stuck:
            def cleanup(self):raise PermissionError('in use')
        self.assertFalse(remove_temp(Stuck(),tries=2))   # gives up quickly and schedules one later retry

    def test_engine_failure_truncated_wav_timeout_and_start_error(self):
        from PySide6.QtCore import QProcess
        cases=[(lambda:self.player.finished(1,QProcess.ExitStatus.NormalExit),'Neural speech failed'),
               (lambda:self.player.finished(0,QProcess.ExitStatus.CrashExit),'Neural speech failed'),
               (self.player.timeout,'timed out'),(self.player.failed,'could not start'),(self.player.playback_error,'playback failed')]
        for action,message in cases:
            with self.subTest(message=message):
                self.events.clear(); self.done.clear(); folder=self.arm()
                action()
                self.assertTrue(any(message in e for e in self.events),self.events)
                self.assertEqual(self.done,[False]); self.assertFalse(self.player.active); self.assertFalse(folder.exists())
        self.events.clear(); self.done.clear(); self.arm(pcm=None)  # engine exited 0 but wrote no WAV
        self.player.finished(0,QProcess.ExitStatus.NormalExit)
        self.assertTrue(any('Neural speech failed' in e for e in self.events)); self.assertEqual(self.done,[False])

    def test_late_signals_after_stop_are_ignored(self):
        from PySide6.QtCore import QProcess
        self.player.finished(0,QProcess.ExitStatus.NormalExit); self.player.failed(); self.player.playback_error()
        self.assertEqual((self.events,self.done),([],[]))

    def test_send_writes_payload_once(self):
        self.arm()
        with patch.object(self.player.process,'write') as write, patch.object(self.player.process,'closeWriteChannel') as close:
            self.player.send()
        write.assert_called_once_with(b'text\n'); close.assert_called_once(); self.assertEqual(self.player.payload,b'')


if __name__=='__main__': unittest.main()
