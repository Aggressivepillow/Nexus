import importlib.util
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from sc_copilot import ollama_watch as watch


def run(w,now,wanted=True):
    """One due check: start it, wait for its thread, return the change."""
    first=w.tick(now,wanted)
    if w.thread is not None:w.thread.join(5)
    return first or w.tick(now,wanted)


class WatchTests(unittest.TestCase):
    def test_off_after_two_failures_then_on_again(self):
        answers=[False,False,False,True];w=watch.Watch(0,probe=lambda:answers.pop(0))
        self.assertIsNone(w.tick(watch.FIRST-1));self.assertIsNone(w.thread)               # time for the tray app to start
        self.assertIsNone(run(w,20));self.assertIsNone(w.tick(21));self.assertIsNone(w.thread)
        self.assertEqual(run(w,40),'off');self.assertIsNone(run(w,60));self.assertEqual(run(w,80),'on')
        self.assertEqual(w.due,80+watch.STEADY)

    def test_nothing_is_checked_when_the_player_does_not_use_it(self):
        calls=[];w=watch.Watch(0,probe=lambda:calls.append(1))
        self.assertIsNone(run(w,500,wanted=False));self.assertEqual(calls,[])
        w=watch.Watch(0,probe=lambda:False);run(w,20);self.assertEqual(run(w,40),'off');self.assertEqual(w.tick(41,wanted=False),'on')

    def test_probe_is_loopback_and_never_raises(self):
        seen=[]
        def refuse(request,timeout):seen.append(request.full_url);raise urllib.error.URLError(ConnectionRefusedError())
        self.assertFalse(watch.answering(refuse));self.assertEqual(seen,['http://127.0.0.1:11434/api/version'])

    def test_starts_only_the_installed_tray_app(self):
        with tempfile.TemporaryDirectory() as d:
            env={'LOCALAPPDATA':d};calls=[]
            for bad in ({},{'LOCALAPPDATA':'relative'},env):self.assertIsNone(watch.app_path(bad))
            with self.assertRaises(OSError):watch.start(env,popen=lambda *a,**k:calls.append(a))
            app=Path(d)/'Programs'/'Ollama'/'ollama app.exe';app.parent.mkdir(parents=True);app.write_bytes(b'')
            watch.start(env,popen=lambda *a,**k:calls.append((a,k)))
            self.assertEqual(calls[0][0],([str(app)],));self.assertNotIn('shell',calls[0][1]);self.assertEqual(len(calls),1)


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class DesktopOllamaTests(unittest.TestCase):
    def test_banner_voice_button_and_recovery(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d,patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            try:
                self.assertTrue(w.ollama_banner.isHidden());self.assertFalse(w.ollama_timer.isActive())   # only main() starts it
                w.watch_ollama();w.ollama_timer.stop()
                changes=iter(['off',None,None,'on'])
                with patch.object(w.ollama_watch,'tick',side_effect=lambda *a:next(changes)),patch.object(watch,'app_path',return_value=Path('x')),\
                     patch.object(w,'can_speak_notice',side_effect=[False,True]),patch.object(w,'speak') as speak,patch.object(w,'warm_model') as warm,patch.object(watch,'start') as start:
                    w.ollama_tick();self.assertFalse(w.ollama_banner.isHidden());self.assertFalse(w.ollama_start.isHidden());speak.assert_not_called()
                    w.ollama_tick();w.ollama_tick();speak.assert_called_once_with(watch.SPOKEN)
                    start.assert_not_called();w.ollama_start.click();start.assert_called_once_with();self.assertFalse(w.ollama_start.isEnabled())
                    start.side_effect=FileNotFoundError();w.start_ollama();self.assertIn('could not be started',w.ollama_note.text())
                    w.ollama_tick();self.assertTrue(w.ollama_banner.isHidden());warm.assert_called_once()
            finally:w.close()


if __name__=='__main__':unittest.main()
