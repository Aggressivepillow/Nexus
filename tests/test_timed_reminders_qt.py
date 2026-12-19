"""Window glue for timed reminders: typed request, due tick, speech deferral. Audio itself is mocked."""
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec('PySide6'),'Qt not installed')
class TimedReminderWindowTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop, timed_reminders
        self.app=QApplication.instance() or QApplication([])
        self.tr=timed_reminders;saved=list(timed_reminders._DEFAULT)
        self.addCleanup(lambda:timed_reminders._DEFAULT.__setitem__(slice(None),saved))
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.data=Path(d.name)
        p=patch.object(desktop,'DATA',self.data);p.start();self.addCleanup(p.stop)
        self.w=desktop.Window();self.addCleanup(lambda:(self.w.close(),self.app.processEvents()))
        self.w.timed_reminder_timer.stop()

    def test_typed_request_sets_reminder_without_model(self):
        w=self.w
        self.assertTrue(w.speak_timed_reminders.isChecked())
        self.assertIs(self.tr.shared(),w.timed_reminders)
        w.question.setText('remind me in 20 minutes to check my refinery')
        with patch.object(w,'run_job') as run_job:w.ask()
        run_job.assert_not_called()
        self.assertIn('Reminder 1 set for 20 minutes',w.output.toPlainText())
        self.assertEqual([r.text for r in w.timed_reminders.items],['check my refinery'])
        self.assertTrue((self.data/'reminders.json').exists())
        self.assertIsNone(w.timed_reminder_command('how is my fuel'))

    def test_due_reminder_is_shown_then_spoken_when_voice_is_idle(self):
        w=self.w
        r=w.timed_reminders.add(60,'check my refinery',now=time.time()-61)
        w.dialogue_queue=[('balanced','busy line')]
        with patch.object(w,'speak') as speak:
            w.check_timed_reminders()
            speak.assert_not_called()
            self.assertIn('Reminder: check your refinery.',w.output.toPlainText())
            self.assertEqual(w.timed_reminders.items,[])
            w.dialogue_queue=[]
            w.check_timed_reminders()
            speak.assert_called_once_with('Reminder: check your refinery.')
            w.check_timed_reminders();speak.assert_called_once()
        self.assertEqual(r.id,1)

    def test_speech_off_and_expiry(self):
        w=self.w
        w.speak_timed_reminders.setChecked(False)
        w.timed_reminders.add(60,'quiet one',now=time.time()-61)
        with patch.object(w,'speak') as speak:
            w.check_timed_reminders();speak.assert_not_called()
        self.assertEqual(w.timed_reminder_speech,[])
        w.speak_timed_reminders.setChecked(True)
        w.timed_reminder_speech=[('old',time.monotonic()-1)]
        with patch.object(w,'speak') as speak:
            w.check_timed_reminders();speak.assert_not_called()

    def test_closing_stops_timer(self):
        w=self.w;w.timed_reminder_timer.start();w.close();self.app.processEvents()
        self.assertFalse(w.timed_reminder_timer.isActive())


if __name__=='__main__':unittest.main()
