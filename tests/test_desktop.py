"""Qt smoke test; Windows audio/game integration is intentionally not mocked as validated."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed')
class DesktopTests(unittest.TestCase):
    def test_create_close_and_defaults(self):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        from sc_copilot import desktop
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(desktop,'DATA',Path(d)):
            w=desktop.Window()
            self.assertEqual(w.tabs.count(),6)
            self.assertFalse(w.speak_replies.isChecked())
            self.assertFalse(w.speak_alerts.isChecked())
            self.assertIsNone(w.recorder.stream)
            self.assertIsNone(w.watcher)
            self.assertFalse(w.wake_armed)
            self.assertFalse(w.hotkey_enabled.isChecked())
            self.assertFalse(w.journal_enabled.isChecked())
            self.assertFalse(w.local_reminders.isChecked())
            self.assertFalse(w.patch_schedule.isChecked())
            self.assertFalse(w.model_tools.isChecked())
            self.assertFalse(w.older_memory.isChecked())
            self.assertFalse(w.overlay.isVisible())
            self.assertEqual(w.plan_kind.count(),118)
            self.assertIn("Loadout comparisons",[w.dashboard_kind.itemText(i) for i in range(w.dashboard_kind.count())])
            self.assertIn("Custom configurations",[w.dashboard_kind.itemText(i) for i in range(w.dashboard_kind.count())])
            self.assertFalse(w.neural_enabled.isChecked())
            self.assertEqual(w.plan_args.text(),'')
            self.assertEqual([w.tabs.tabText(i) for i in range(w.tabs.count())],['Command deck','Operations','Settings','Diagnostics','Planner','Dashboards'])
            from sc_copilot.configuration_qt import ConfigurationEditor
            ed=ConfigurationEditor(w.kb,w);ed.port.setText('root');ed.add(False);ed.port.setText('child');ed.add(True)
            self.assertEqual(ed.manifest()[0]['children'][0]['port'],'child');ed.remove();self.assertEqual(ed.manifest()[0]['children'],[]);ed.close()
            from PySide6.QtCore import QEventLoop,QTimer
            import threading
            started=threading.Event(); release=threading.Event(); results=[]
            def work():
                started.set();release.wait(2);return 'done'
            self.assertTrue(w.run_job(work,results.append));self.assertTrue(started.wait(1))
            w.question.setText('keep this question');w.ask();self.assertEqual(w.question.text(),'keep this question')
            self.assertFalse(w.run_job(lambda:'unexpected'))
            w.run_command('/help');self.assertEqual(w.question.text(),'keep this question')
            self.assertEqual(w.peer_workers,{})
            release.set();loop=QEventLoop();poll=QTimer();poll.setInterval(10)
            poll.timeout.connect(lambda:loop.quit() if w.worker is None else None);poll.start();QTimer.singleShot(3000,loop.quit);loop.exec();poll.stop()
            self.assertIsNone(w.worker);self.assertEqual(results,['done'])
            w.close(); app.processEvents()
