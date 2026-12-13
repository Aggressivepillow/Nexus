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
            self.assertEqual(w.plan_kind.count(),76)
            self.assertFalse(w.neural_enabled.isChecked())
            self.assertEqual(w.plan_args.text(),'')
            w.close(); app.processEvents()
